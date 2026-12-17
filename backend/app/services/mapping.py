from difflib import SequenceMatcher

from app.services.llm import SYSTEM_GUARD, LLMProvider
from app.services.profiler import canonical, tokens

MIN_CONFIDENCE = 0.35
AMBIGUITY_GAP = 0.08


def _score(rc: dict, ic: dict) -> tuple[float, list[str]]:
    ev: list[str] = []
    rt, it = " ".join(tokens(rc["name"])), " ".join(tokens(ic["name"]))
    name_sim = SequenceMatcher(None, rt, it).ratio()
    ca, cb = canonical(rc["name"]), canonical(ic["name"])
    overlap = len(ca & cb) / len(ca | cb) if ca | cb else 0.0
    if overlap:
        ev.append(f"shared concepts: {', '.join(sorted(ca & cb))}")
    if name_sim > 0.6:
        ev.append(f"similar names ({name_sim:.0%})")
    rv, iv = set(rc.get("valueSample", [])), set(ic.get("valueSample", []))
    vo = len(rv & iv) / len(rv | iv) if rv and iv else 0.0
    if vo:
        ev.append(f"{len(rv & iv)} sample values overlap")
    sem = 1.0 if rc["semantic"] == ic["semantic"] and rc["semantic"] not in ("text",) else 0.0
    if sem:
        ev.append(f"both look like '{rc['semantic']}'")
    numeric = {"integer", "decimal"}
    compat = 1.0 if rc["inferredType"] == ic["inferredType"] or (
        rc["inferredType"] in numeric and ic["inferredType"] in numeric) else 0.0
    if compat:
        ev.append(f"compatible types ({rc['inferredType']})")
    score = 0.30 * name_sim + 0.25 * overlap + 0.20 * vo + 0.15 * sem + 0.10 * compat
    # A column may not map to a different semantic kind on name alone
    if rc["semantic"] != ic["semantic"] and vo == 0:
        score *= 0.7
    return round(score, 3), ev


def suggest_mappings(ref_profile: dict, in_profile: dict) -> dict:
    ref_cols, in_cols = ref_profile["columns"], in_profile["columns"]
    scored: dict[str, list[tuple[float, str, list[str]]]] = {}
    for rc in ref_cols:
        rows = []
        for ic in in_cols:
            sc, ev = _score(rc, ic)
            rows.append((sc, ic["name"], ev))
        scored[rc["name"]] = sorted(rows, key=lambda x: x[0], reverse=True)

    # greedy global assignment: each input column used at most once
    pairs = sorted(((s[0][0], r) for r, s in scored.items() if s), reverse=True)
    used: set[str] = set()
    result: dict[str, dict] = {}
    for _, r in pairs:
        for sc, name, ev in scored[r]:
            if name not in used and sc >= MIN_CONFIDENCE:
                second = next((x for x in scored[r] if x[1] != name and x[1] not in used), None)
                result[r] = {
                    "referenceField": r, "inputField": name, "confidence": sc, "evidence": ev,
                    "ambiguous": bool(second and sc - second[0] < AMBIGUITY_GAP),
                    "alternatives": [{"inputField": x[1], "confidence": x[0]} for x in scored[r][:3] if x[1] != name],
                    "source": "heuristic",
                }
                used.add(name)
                break
    mappings = [result.get(rc["name"]) or {
        "referenceField": rc["name"], "inputField": None, "confidence": 0.0, "evidence": [],
        "ambiguous": False, "alternatives": [], "source": "heuristic"} for rc in ref_cols]
    key_candidates = [rc["name"] for rc in ref_cols
                      if rc["semantic"] == "identifier" and rc.get("isUnique") and rc["name"] in result]
    return {"mappings": mappings, "keyCandidates": key_candidates}


async def refine_with_llm(llm: LLMProvider, ref_profile: dict, in_profile: dict, suggestion: dict) -> dict:
    """Ask the LLM about unmapped/ambiguous columns. Only column names/types are sent. Output is
    validated against real columns, and every LLM suggestion is flagged for human confirmation."""
    ref_names = {c["name"] for c in ref_profile["columns"]}
    in_names = {c["name"] for c in in_profile["columns"]}
    todo = [m for m in suggestion["mappings"] if m["inputField"] is None or m["ambiguous"]]
    if not todo:
        return suggestion
    meta = lambda p: [{"name": c["name"], "type": c["inferredType"], "semantic": c["semantic"]} for c in p["columns"]]
    schema = {"type": "object", "properties": {"mappings": {"type": "array", "items": {
        "type": "object", "properties": {"referenceField": {"type": "string"}, "inputField": {"type": "string"},
                                         "confidence": {"type": "number"}, "reason": {"type": "string"}},
        "required": ["referenceField", "inputField", "confidence", "reason"]}}}, "required": ["mappings"]}
    prompt = ("<data>" + str({"reference": meta(ref_profile), "input": meta(in_profile),
                              "unresolved": [m["referenceField"] for m in todo]}) + "</data>\n"
              "Suggest an input column for each unresolved reference column, if one plausibly exists.")
    try:
        out = await llm.generate_structured_output(SYSTEM_GUARD, prompt, schema)
    except Exception:
        return suggestion
    by_ref = {m["referenceField"]: m for m in suggestion["mappings"]}
    todo_refs = {m["referenceField"] for m in todo}
    taken = {m["inputField"] for m in suggestion["mappings"]
             if m["inputField"] and m["referenceField"] not in todo_refs}
    for s in out.get("mappings", []):
        r, i = s.get("referenceField"), s.get("inputField")
        if r in ref_names and i in in_names and i not in taken and r in by_ref:
            m = by_ref[r]
            if m["inputField"] is None:
                m.update(inputField=i, confidence=round(min(float(s.get("confidence", 0.5)), 0.7), 2),
                         source="llm", ambiguous=True, evidence=[f"LLM: {str(s.get('reason', ''))[:200]}"])
                taken.add(i)
    return suggestion
