"""Natural-language -> RuleSet. LLM path (if configured) or deterministic heuristic fallback.
Either way the result is validated by the strict Pydantic schema and against real columns."""
import json
import re

from pydantic import ValidationError

from app.models import RuleSet, check_columns, summarize
from app.services.llm import SYSTEM_GUARD, LLMProvider
from app.services.profiler import canonical

_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent)")
_NORM_HINT = re.compile(r"punctuat|case|space|normali[sz]|whitespace|ignore", re.I)


def _col(profile: dict, name: str) -> dict:
    return next(c for c in profile["columns"] if c["name"] == name)


def heuristic_ruleset(prompt: str, mappings: list[dict], key_fields: list[str], ref_profile: dict) -> dict:
    maps = [m for m in mappings if m.get("inputField")]
    if not maps:
        raise ValueError("No accepted field mappings; accept at least a key mapping first.")
    keys = [m for m in maps if m["referenceField"] in key_fields] or \
           [next((m for m in maps if _col(ref_profile, m["referenceField"])["semantic"] == "identifier"), maps[0])]
    key_refs = {k["referenceField"] for k in keys}
    prompt_concepts = set()
    for w in re.findall(r"[A-Za-z]+", prompt):
        prompt_concepts |= canonical(w)
    others = [m for m in maps if m["referenceField"] not in key_refs]
    mentioned = [m for m in others if canonical(m["referenceField"]) & prompt_concepts
                 or canonical(m["inputField"]) & prompt_concepts]
    chosen = mentioned or others
    pct = _PCT.search(prompt)
    rules = []
    for m in chosen:
        c = _col(ref_profile, m["referenceField"])
        base = {"referenceField": m["referenceField"], "inputField": m["inputField"]}
        if c["inferredType"] == "date":
            rules.append({**base, "operator": "DATE_EQUALS"})
        elif c["inferredType"] in ("integer", "decimal"):
            if pct:
                rules.append({**base, "operator": "PERCENT_DIFFERENCE_LTE", "threshold": float(pct.group(1))})
            else:
                rules.append({**base, "operator": "NUMERIC_EQUALS"})
        elif _NORM_HINT.search(prompt):
            rules.append({**base, "operator": "NORMALIZED_EQUALS",
                          "normalization": ["trim", "uppercase", "collapse_spaces", "strip_punctuation"]})
        else:
            rules.append({**base, "operator": "EQUALS"})
    if not rules:
        rules = [{"inputField": keys[0]["inputField"], "operator": "REQUIRED"}]
    return {
        "ruleName": "Generated validation",
        "version": 1,
        "match": {"strategy": "composite" if len(keys) > 1 else "single",
                  "fields": [{"referenceField": k["referenceField"], "inputField": k["inputField"],
                              "normalization": ["trim", "uppercase"]} for k in keys]},
        "condition": "AND",
        "rules": rules,
    }


async def generate_ruleset(llm: LLMProvider | None, prompt: str, mappings: list[dict], key_fields: list[str],
                           ref_profile: dict, in_profile: dict) -> dict:
    ref_cols = [c["name"] for c in ref_profile["columns"]]
    in_cols = [c["name"] for c in in_profile["columns"]]
    warnings: list[str] = []
    raw, source = None, "heuristic"

    if llm is not None:
        schema = RuleSet.model_json_schema()
        ctx = {"referenceColumns": [{"name": c["name"], "type": c["inferredType"]} for c in ref_profile["columns"]],
               "inputColumns": [{"name": c["name"], "type": c["inferredType"]} for c in in_profile["columns"]],
               "approvedMappings": [{"referenceField": m["referenceField"], "inputField": m["inputField"]}
                                    for m in mappings if m.get("inputField")],
               "keyFields": key_fields}
        user = f"<data>{json.dumps(ctx)}</data>\nRequest (from the user): {prompt}"
        error = None
        for _ in range(2):
            try:
                candidate = await llm.generate_structured_output(
                    SYSTEM_GUARD, user + (f"\nPrevious output was invalid: {error}" if error else ""), schema)
                rs = RuleSet.model_validate(candidate)
                col_errors = check_columns(rs, ref_cols, in_cols)
                if col_errors:
                    raise ValueError("; ".join(col_errors))
                raw, source = rs.model_dump(exclude_none=True), "llm"
                break
            except (ValidationError, ValueError, KeyError) as e:
                error = str(e)[:500]
            except Exception as e:  # configured provider failure must be visible, not silently downgraded
                raise RuntimeError(f"Ollama rule generation failed: {str(e)[:400]}") from e
        if raw is None:
            raise RuntimeError(f"LLM could not generate a valid RuleSet: {error or 'invalid model response'}")

    if raw is None:
        raw = heuristic_ruleset(prompt, mappings, key_fields, ref_profile)
    rs = RuleSet.model_validate(raw)
    errors = check_columns(rs, ref_cols, in_cols)
    return {"ruleSet": rs.model_dump(exclude_none=True), "source": source, "summary": summarize(rs),
            "warnings": warnings, "errors": errors}
