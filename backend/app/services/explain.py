"""Evidence-grounded exception explanations + correction proposals.

The deterministic text is always produced from the real validation result. If an LLM is configured it may
rephrase, but its output is rejected if it contains numbers/ids that are not in the evidence."""
import json
import re

from dateutil import parser as dateparser

from app.services.engine import parse_date
from app.services.llm import SYSTEM_GUARD, LLMProvider

HYPOTHESES = {
    "MISSING_IN_INPUT": ["The partner has not sent this record yet.", "The key is formatted differently in the input file.",
                         "The record was filtered out upstream."],
    "UNEXPECTED_IN_INPUT": ["The record is new and not yet in the reference.", "A typo in the key prevents matching."],
    "DUPLICATE_INPUT": ["The record was sent twice.", "A correction was appended instead of replacing the original."],
    "DUPLICATE_REFERENCE": ["The reference data contains a duplicate load."],
    "INVALID_KEY": ["The key column was left blank by the source system."],
}
OP_HYPOTHESES = {
    "NORMALIZED_EQUALS": "The values are genuinely different, or differ in more than punctuation/case/spacing.",
    "EQUALS": "The values differ in spelling, case or whitespace.",
    "PERCENT_DIFFERENCE_LTE": "The quantity was changed, rounded or recalculated by the sender.",
    "ABS_DIFFERENCE_LTE": "The quantity was changed, rounded or recalculated by the sender.",
    "NUMERIC_EQUALS": "The numbers were changed, rounded or recalculated by the sender.",
    "DATE_EQUALS": "A different date format or time zone may have been used, or the date genuinely changed.",
    "DATE_DIFF_DAYS_LTE": "The date moved by more than the allowed tolerance.",
    "REQUIRED": "The sender did not populate a mandatory field.",
}


def deterministic_explanation(ex: dict) -> dict:
    t = ex["type"]
    if t == "MISMATCH":
        parts = []
        for f in ex["failures"]:
            parts.append(f"Rule {f['operator']} on {f['referenceField'] or '-'} → {f['inputField']} failed: "
                         f"reference value '{f['referenceValue']}', input value '{f['inputValue']}'"
                         + (f" ({f['detail']})" if f["detail"] else "") + ".")
        text = f"Record {ex['key']} was found in both files but {len(ex['failures'])} rule(s) failed. " + " ".join(parts)
        hyps = list(dict.fromkeys(OP_HYPOTHESES[f["operator"]] for f in ex["failures"]))
        action = "Review the highlighted fields with the data owner; apply a suggested correction only if confirmed."
    else:
        text = f"{ex['message']} (key {ex['key']})."
        hyps = HYPOTHESES.get(t, [])
        action = "Confirm with the data owner whether this record is expected."
    return {"explanation": text, "hypotheses": hyps, "suggestedAction": action,
            "hypothesesNote": "Possible causes are hypotheses, not confirmed facts.", "source": "deterministic"}


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,/\-:]\d+)*", s))


async def explain(llm: LLMProvider | None, ex: dict) -> dict:
    base = deterministic_explanation(ex)
    if llm is None:
        return base
    evidence = {k: ex[k] for k in ("type", "key", "referenceRow", "inputRow", "message", "failures")}
    ev_text = json.dumps(evidence)
    schema = {"type": "object", "properties": {"explanation": {"type": "string"},
                                               "hypotheses": {"type": "array", "items": {"type": "string"}},
                                               "suggestedAction": {"type": "string"}},
              "required": ["explanation", "hypotheses", "suggestedAction"]}
    try:
        out = await llm.generate_structured_output(
            SYSTEM_GUARD + " Explain the validation failure in plain language using ONLY the evidence. "
            "Label causes as possible hypotheses.", f"<data>{ev_text}</data>", schema)
        produced = " ".join([out["explanation"], out["suggestedAction"], *out["hypotheses"]])
        if _tokens(produced) - _tokens(ev_text):
            base["groundingCheck"] = "failed: model introduced values not in evidence; deterministic text shown"
            return base
        return {**out, "hypothesesNote": base["hypothesesNote"], "source": "llm", "groundingCheck": "passed"}
    except Exception as exc:
        return {**base, "aiError": str(exc)[:350], "source": "deterministic_fallback"}


def build_corrections(run_id: str, exceptions: list[dict]) -> list[dict]:
    """Proposals only. Nothing is applied until a reviewer approves."""
    out: list[dict] = []
    for ex in exceptions:
        if ex["type"] != "MISMATCH":
            continue
        for f in ex["failures"]:
            if not f["referenceField"] or f["referenceValue"] is None or f["operator"] == "REQUIRED":
                continue
            confidence, why = "low", "Reference value is proposed because the values differ; verify which side is correct."
            if f["operator"] in ("DATE_EQUALS", "DATE_DIFF_DAYS_LTE") and f["inputValue"]:
                try:
                    ref_d = parse_date(f["referenceValue"], f["format"])
                    reads = {dateparser.parse(f["inputValue"], dayfirst=d).date() for d in (False, True)}
                    if ref_d in reads:
                        confidence = "medium"
                        why = ("Input can be read as the same calendar date in a different format; reference "
                               "format proposed." + (" Day/month order is ambiguous - verify." if len(reads) > 1 else ""))
                except Exception:
                    pass
            if f["operator"] == "NORMALIZED_EQUALS":
                why = "Reference spelling proposed as the standardized value; the values differ beyond normalization."
            out.append({
                "id": f"{run_id}.c{len(out) + 1}", "exceptionId": ex["id"], "rowNumber": ex["inputRow"],
                "inputField": f["inputField"], "originalValue": f["inputValue"],
                "proposedValue": f["referenceValue"], "rationale": why, "confidence": confidence,
                "status": "pending", "reviewer": None, "reviewedAt": None, "finalValue": None,
            })
    return out


async def analyze_validation(llm: LLMProvider | None, summary: dict, exceptions: list[dict], anomalies: list[dict]) -> dict:
    """Use the configured LLM to interpret deterministic validation outcomes; it never changes pass/fail."""
    if llm is None:
        return {"source": "disabled", "status": "not_configured",
                "overview": "AI insights are disabled. Configure DVC_LLM_PROVIDER=ollama to enable local AI analysis.",
                "topIssues": [], "recommendations": []}

    evidence = {
        "deterministicSummary": summary,
        "exceptionCount": len(exceptions),
        "exceptions": [{
            "type": e.get("type"), "key": e.get("key"), "message": e.get("message"),
            "failedFields": [{"field": f.get("inputField"), "operator": f.get("operator"),
                              "detail": f.get("detail")} for f in e.get("failures", [])]
        } for e in exceptions[:20]],
        "anomalies": [{"field": a.get("field"), "reason": a.get("reason")} for a in anomalies[:10]],
    }
    schema = {
        "type": "object",
        "properties": {
            "overview": {"type": "string"},
            "topIssues": {"type": "array", "items": {"type": "string"}},
            "recommendations": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["overview", "topIssues", "recommendations"],
    }
    system = SYSTEM_GUARD + (
        " You are analyzing the results of a deterministic file validation run. "
        "Explain patterns and recommend investigation steps using only the supplied evidence. "
        "Do not change, infer, or override validation statuses or counts. Clearly distinguish observed issues from hypotheses."
    )
    try:
        result = await llm.generate_structured_output(system, f"<data>{json.dumps(evidence, default=str)}</data>", schema)
        return {**result, "source": "ollama", "status": "completed", "model": "local Ollama"}
    except Exception as exc:
        return {"source": "ollama", "status": "unavailable",
                "overview": f"AI analysis could not be completed: {str(exc)[:350]}",
                "topIssues": [], "recommendations": [], "error": str(exc)[:500]}
