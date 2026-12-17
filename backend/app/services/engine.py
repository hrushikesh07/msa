"""Deterministic validation engine. No LLM, no eval, no dynamic code: a typed evaluator over an
allowlisted operator set. Same inputs + same rule version => same output."""
import re
from datetime import datetime

import pandas as pd
from dateutil import parser as dateparser

from app.models import Condition, Rule, RuleGroup, RuleSet

ENGINE_VERSION = "1.0"
DEFAULT_NORM = ["trim", "uppercase", "collapse_spaces"]
_FMT = [("yyyy", "%Y"), ("yy", "%y"), ("MM", "%m"), ("dd", "%d"), ("HH", "%H"), ("mm", "%M"), ("ss", "%S")]


class _Unparseable(Exception):
    pass


def clean(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def apply_norm(value, steps):
    if value is None:
        return None
    s = str(value)
    for step in steps:
        if step == "trim":
            s = s.strip()
        elif step == "uppercase":
            s = s.upper()
        elif step == "lowercase":
            s = s.lower()
        elif step == "collapse_spaces":
            s = re.sub(r"\s+", " ", s).strip()
        elif step == "strip_punctuation":
            s = re.sub(r"[^\w\s]", "", s)
        elif step == "remove_leading_zeros":
            s = s.lstrip("0") or "0"
    return s


def to_strptime(fmt: str) -> str:
    for a, b in _FMT:
        fmt = fmt.replace(a, b)
    return fmt


def parse_number(v: str) -> float:
    try:
        return float(str(v).replace(",", "").replace(" ", ""))
    except ValueError:
        raise _Unparseable(f"'{v}' is not a valid number")


def parse_date(v: str, fmt: str | None):
    try:
        if fmt:
            return datetime.strptime(v.strip(), to_strptime(fmt)).date()
        return dateparser.parse(v, dayfirst=False).date()
    except (ValueError, OverflowError):
        raise _Unparseable(f"'{v}' does not match date format {fmt}" if fmt else f"'{v}' is not a valid date")


def _compare(rule: Rule, rv: str, iv: str) -> tuple[bool, str]:
    op = rule.operator
    if op == "EQUALS":
        return rv == iv, "" if rv == iv else "values are not equal"
    if op == "NORMALIZED_EQUALS":
        steps = rule.normalization or DEFAULT_NORM
        a, b = apply_norm(rv, steps), apply_norm(iv, steps)
        return a == b, "" if a == b else f"values differ after normalization ({', '.join(steps)})"
    if op in ("NUMERIC_EQUALS", "ABS_DIFFERENCE_LTE", "PERCENT_DIFFERENCE_LTE"):
        a, b = parse_number(rv), parse_number(iv)
        diff = abs(b - a)
        if op == "NUMERIC_EQUALS":
            return diff <= 1e-9, "" if diff <= 1e-9 else f"numeric difference {diff:g}"
        if op == "ABS_DIFFERENCE_LTE":
            ok = diff <= rule.threshold
            return ok, f"absolute difference {diff:g} (limit {rule.threshold:g})"
        if a == 0:
            return b == 0, "reference is 0 and input is not" if b != 0 else ""
        pct = diff / abs(a) * 100
        return pct <= rule.threshold, f"difference {pct:.2f}% (limit {rule.threshold:g}%)"
    if op in ("DATE_EQUALS", "DATE_DIFF_DAYS_LTE"):
        da, db = parse_date(rv, rule.format), parse_date(iv, rule.inputFormat or rule.format)
        days = abs((db - da).days)
        if op == "DATE_EQUALS":
            return days == 0, "" if days == 0 else f"dates differ by {days} day(s)"
        return days <= rule.threshold, f"dates differ by {days} day(s) (limit {rule.threshold:g})"
    raise ValueError(f"unsupported operator {op}")


def _when_ok(c: Condition | None, ref: dict, inp: dict) -> bool:
    if c is None:
        return True
    v = clean((ref if c.side == "reference" else inp).get(c.field))
    return {"EMPTY": v is None, "NOT_EMPTY": v is not None,
            "EQUALS": v == c.value, "NOT_EQUALS": v != c.value}[c.operator]


def eval_leaf(rule: Rule, ref: dict, inp: dict) -> dict | None:
    """Returns None when the rule does not apply (conditional), else a result dict."""
    if not _when_ok(rule.when, ref, inp):
        return None
    iv = clean(inp.get(rule.inputField))
    rv = clean(ref.get(rule.referenceField)) if rule.referenceField else None
    if rule.operator == "REQUIRED":
        ok, detail = iv is not None, "" if iv is not None else "required input value is missing"
    elif rv is None and iv is None:
        ok, detail = True, "both empty"
    elif rv is None:
        ok, detail = False, "reference value is empty"
    elif iv is None:
        ok, detail = False, "input value is empty"
    else:
        try:
            ok, detail = _compare(rule, rv, iv)
        except _Unparseable as e:
            ok, detail = False, str(e)
    return {"passed": ok, "operator": rule.operator, "referenceField": rule.referenceField,
            "inputField": rule.inputField, "referenceValue": rv, "inputValue": iv, "detail": detail,
            "format": rule.format, "threshold": rule.threshold}


def eval_node(node, ref: dict, inp: dict) -> tuple[bool, list[dict]]:
    """Returns (passed, failing leaf results that explain a failure)."""
    if isinstance(node, RuleGroup):
        results = [eval_node(c, ref, inp) for c in node.rules]
        if node.condition == "AND":
            ok = all(r[0] for r in results)
        else:
            ok = any(r[0] for r in results)
        fails = [] if ok else [f for r in results for f in r[1]]
        return ok, fails
    res = eval_leaf(node, ref, inp)
    if res is None or res["passed"]:
        return True, []
    return False, [res]


def _key(row: dict, fields, side: str):
    parts = []
    for f in fields:
        col = f.referenceField if side == "ref" else f.inputField
        v = clean(row.get(col))
        if v is None:
            return None
        parts.append(apply_norm(v, f.normalization))
    return tuple(parts)


def _label(key) -> str:
    return " | ".join(key)


def run_validation(ref_df: pd.DataFrame, in_df: pd.DataFrame, rs: RuleSet) -> dict:
    ref_rows, in_rows = ref_df.to_dict("records"), in_df.to_dict("records")
    fields = rs.match.fields
    exceptions: list[dict] = []

    def add(type_, key, ref_idx=None, in_idx=None, failures=None, severity="error", message=""):
        exceptions.append({"type": type_, "severity": severity, "key": key,
                           "referenceRow": None if ref_idx is None else ref_idx + 2,
                           "inputRow": None if in_idx is None else in_idx + 2,
                           "failures": failures or [], "message": message})

    def index(rows, side):
        idx: dict[tuple, list[int]] = {}
        for i, row in enumerate(rows):
            k = _key(row, fields, side)
            if k is None:
                add("INVALID_KEY", f"{side} row {i + 2}", ref_idx=i if side == "ref" else None,
                    in_idx=i if side == "in" else None,
                    message=f"Match key is empty in {'reference' if side == 'ref' else 'input'} file")
            else:
                idx.setdefault(k, []).append(i)
        return idx

    ref_idx, in_idx = index(ref_rows, "ref"), index(in_rows, "in")
    for k, rows in ref_idx.items():
        if len(rows) > 1:
            add("DUPLICATE_REFERENCE", _label(k), ref_idx=rows[0],
                message=f"Key appears {len(rows)} times in reference (rows {', '.join(str(r + 2) for r in rows)})")
    for k, rows in in_idx.items():
        if len(rows) > 1:
            add("DUPLICATE_INPUT", _label(k), in_idx=rows[0],
                message=f"Key appears {len(rows)} times in input (rows {', '.join(str(r + 2) for r in rows)})")

    passed = mismatched = 0
    for k, rrows in ref_idx.items():
        if k not in in_idx:
            add("MISSING_IN_INPUT", _label(k), ref_idx=rrows[0], message="Record exists in reference but not in input")
            continue
        ref, inp = ref_rows[rrows[0]], in_rows[in_idx[k][0]]
        results = [eval_node(n, ref, inp) for n in rs.rules]
        ok = all(r[0] for r in results) if rs.condition == "AND" else any(r[0] for r in results)
        if ok:
            passed += 1
        else:
            mismatched += 1
            fails = [f for r in results for f in r[1]]
            add("MISMATCH", _label(k), ref_idx=rrows[0], in_idx=in_idx[k][0], failures=fails,
                message=f"{len(fails)} rule(s) failed")
    for k, irows in in_idx.items():
        if k not in ref_idx:
            add("UNEXPECTED_IN_INPUT", _label(k), in_idx=irows[0], severity="warning",
                message="Record exists in input but not in reference")

    for n, ex in enumerate(exceptions, 1):
        ex["seq"] = n
    count = lambda t: sum(1 for e in exceptions if e["type"] == t)
    summary = {
        "referenceRows": len(ref_rows), "inputRows": len(in_rows), "passed": passed, "mismatched": mismatched,
        "missingInInput": count("MISSING_IN_INPUT"), "unexpectedInInput": count("UNEXPECTED_IN_INPUT"),
        "duplicateReference": count("DUPLICATE_REFERENCE"), "duplicateInput": count("DUPLICATE_INPUT"),
        "invalidKey": count("INVALID_KEY"), "exceptions": len(exceptions),
        # share of reference records that matched an input record and satisfied every rule
        "passRate": round(100 * passed / len(ref_rows), 2) if ref_rows else 0.0,
    }
    return {"summary": summary, "exceptions": exceptions}
