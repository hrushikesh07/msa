import pandas as pd

from app.models import RuleSet
from app.services.engine import run_validation

RS = {
    "ruleName": "t", "match": {"strategy": "single", "fields": [
        {"referenceField": "id", "inputField": "cid", "normalization": ["trim", "uppercase"]}]},
    "rules": [
        {"referenceField": "name", "inputField": "cust", "operator": "NORMALIZED_EQUALS",
         "normalization": ["trim", "uppercase", "strip_punctuation"]},
        {"referenceField": "qty", "inputField": "q", "operator": "PERCENT_DIFFERENCE_LTE", "threshold": 2},
        {"referenceField": "d", "inputField": "dd", "operator": "DATE_EQUALS", "format": "yyyy-MM-dd"},
    ],
}


def frames(ref, inp):
    return (pd.DataFrame(ref, columns=["id", "name", "qty", "d"]),
            pd.DataFrame(inp, columns=["cid", "cust", "q", "dd"]))


def test_pass_and_normalization():
    r, i = frames([["A1", "Acme Corp", "100", "2026-01-01"]], [["a1 ", "ACME CORP.", "101", "2026-01-01"]])
    out = run_validation(r, i, RuleSet.model_validate(RS))
    assert out["summary"]["passed"] == 1 and out["summary"]["exceptions"] == 0


def test_all_exception_types():
    r, i = frames(
        [["A1", "x", "100", "2026-01-01"], ["A2", "x", "100", "2026-01-01"], ["A3", "x", "100", "2026-01-01"]],
        [["A1", "x", "110", "01/01/2026"], ["A3", "x", "100", "2026-01-01"], ["A3", "x", "100", "2026-01-01"],
         ["Z9", "x", "1", "2026-01-01"]])
    out = run_validation(r, i, RuleSet.model_validate(RS))
    types = sorted(e["type"] for e in out["exceptions"])
    assert types == ["DUPLICATE_INPUT", "MISMATCH", "MISSING_IN_INPUT", "UNEXPECTED_IN_INPUT"]
    mm = next(e for e in out["exceptions"] if e["type"] == "MISMATCH")
    assert {f["operator"] for f in mm["failures"]} == {"PERCENT_DIFFERENCE_LTE", "DATE_EQUALS"}
    assert out["summary"]["passed"] == 1


def test_or_group_reports_nothing_when_satisfied():
    rs = dict(RS, rules=[{"condition": "OR", "rules": [
        {"referenceField": "qty", "inputField": "q", "operator": "NUMERIC_EQUALS"},
        {"referenceField": "name", "inputField": "cust", "operator": "EQUALS"}]}])
    r, i = frames([["A1", "x", "100", "2026-01-01"]], [["A1", "x", "999", "2026-01-01"]])
    assert run_validation(r, i, RuleSet.model_validate(rs))["summary"]["passed"] == 1


def test_deterministic():
    r, i = frames([["A1", "x", "100", "2026-01-01"]], [["A1", "y", "100", "2026-01-01"]])
    rs = RuleSet.model_validate(RS)
    assert run_validation(r, i, rs) == run_validation(r, i, rs)
