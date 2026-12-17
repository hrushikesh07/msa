"""Strict, versioned rule schema. Anything not in this schema is rejected.

The LLM may only *produce* JSON for this schema; the typed evaluator in
services/engine.py is the only thing that executes rules.
"""
from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

Normalization = Literal[
    "trim", "uppercase", "lowercase", "collapse_spaces", "strip_punctuation", "remove_leading_zeros"
]
Operator = Literal[
    "EQUALS", "NORMALIZED_EQUALS", "NUMERIC_EQUALS", "ABS_DIFFERENCE_LTE",
    "PERCENT_DIFFERENCE_LTE", "DATE_EQUALS", "DATE_DIFF_DAYS_LTE", "REQUIRED",
]
THRESHOLD_OPS = {"ABS_DIFFERENCE_LTE", "PERCENT_DIFFERENCE_LTE", "DATE_DIFF_DAYS_LTE"}
MAX_DEPTH = 5
MAX_LEAVES = 100


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MatchField(Strict):
    referenceField: str = Field(min_length=1, max_length=200)
    inputField: str = Field(min_length=1, max_length=200)
    normalization: list[Normalization] = Field(default_factory=lambda: ["trim", "uppercase"])


class Match(Strict):
    strategy: Literal["single", "composite"] = "single"
    fields: list[MatchField] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def _check(self):
        if self.strategy == "single" and len(self.fields) != 1:
            raise ValueError("strategy 'single' requires exactly one match field")
        return self


class Condition(Strict):
    """Conditional rule: the rule only applies when this condition is true."""
    side: Literal["reference", "input"]
    field: str
    operator: Literal["EQUALS", "NOT_EQUALS", "EMPTY", "NOT_EMPTY"]
    value: Optional[str] = None


class Rule(Strict):
    referenceField: Optional[str] = None
    inputField: str = Field(min_length=1, max_length=200)
    operator: Operator
    normalization: list[Normalization] = Field(default_factory=list)
    threshold: Optional[float] = Field(default=None, ge=0)
    format: Optional[str] = Field(default=None, max_length=40)
    inputFormat: Optional[str] = Field(default=None, max_length=40)
    when: Optional[Condition] = None

    @model_validator(mode="after")
    def _check(self):
        if self.operator != "REQUIRED" and not self.referenceField:
            raise ValueError(f"operator {self.operator} requires referenceField")
        if self.operator in THRESHOLD_OPS and self.threshold is None:
            raise ValueError(f"operator {self.operator} requires threshold")
        return self


class RuleGroup(Strict):
    condition: Literal["AND", "OR"] = "AND"
    rules: list[Union[Rule, RuleGroup]] = Field(min_length=1)


RuleNode = Union[Rule, RuleGroup]


class RuleSet(Strict):
    ruleName: str = Field(min_length=1, max_length=120)
    version: int = Field(default=1, ge=1)
    match: Match
    condition: Literal["AND", "OR"] = "AND"
    rules: list[Union[Rule, RuleGroup]] = Field(min_length=1)

    @model_validator(mode="after")
    def _limits(self):
        def walk(nodes, depth):
            if depth > MAX_DEPTH:
                raise ValueError(f"rule nesting deeper than {MAX_DEPTH}")
            n = 0
            for node in nodes:
                n += walk(node.rules, depth + 1) if isinstance(node, RuleGroup) else 1
            return n

        if walk(self.rules, 1) > MAX_LEAVES:
            raise ValueError(f"more than {MAX_LEAVES} rules")
        return self


RuleGroup.model_rebuild()
RuleSet.model_rebuild()


def leaves(nodes) -> list[Rule]:
    out: list[Rule] = []
    for n in nodes:
        out.extend(leaves(n.rules) if isinstance(n, RuleGroup) else [n])
    return out


def field_pairs(rs: RuleSet) -> list[tuple[str, str]]:
    pairs = [(f.referenceField, f.inputField) for f in rs.match.fields]
    pairs += [(r.referenceField, r.inputField) for r in leaves(rs.rules) if r.referenceField]
    seen, out = set(), []
    for p in pairs:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def check_columns(rs: RuleSet, ref_cols: list[str], in_cols: list[str]) -> list[str]:
    """Return errors for fields that do not exist in the actual file schemas."""
    errors = []
    for f in rs.match.fields:
        if f.referenceField not in ref_cols:
            errors.append(f"match.referenceField '{f.referenceField}' not in reference file")
        if f.inputField not in in_cols:
            errors.append(f"match.inputField '{f.inputField}' not in input file")

    def conds(r: Rule):
        if r.when:
            cols = ref_cols if r.when.side == "reference" else in_cols
            if r.when.field not in cols:
                errors.append(f"'when' field '{r.when.field}' not in {r.when.side} file")

    for r in leaves(rs.rules):
        if r.referenceField and r.referenceField not in ref_cols:
            errors.append(f"referenceField '{r.referenceField}' not in reference file")
        if r.inputField not in in_cols:
            errors.append(f"inputField '{r.inputField}' not in input file")
        conds(r)
    return errors


def summarize(rs: RuleSet) -> list[str]:
    lines = [f"Match records where " + " AND ".join(
        f"reference.{f.referenceField} = input.{f.inputField} (normalized: {', '.join(f.normalization) or 'none'})"
        for f in rs.match.fields)]

    def describe(r: Rule) -> str:
        a, b = r.referenceField, r.inputField
        t = {
            "EQUALS": f"{b} must equal reference {a} exactly",
            "NORMALIZED_EQUALS": f"{b} must equal reference {a} after {', '.join(r.normalization) or 'default normalization'}",
            "NUMERIC_EQUALS": f"{b} must be numerically equal to reference {a}",
            "ABS_DIFFERENCE_LTE": f"|{b} - {a}| must be <= {r.threshold}",
            "PERCENT_DIFFERENCE_LTE": f"{b} must be within {r.threshold}% of reference {a}",
            "DATE_EQUALS": f"{b} must be the same date as reference {a}" + (f" (format {r.format})" if r.format else ""),
            "DATE_DIFF_DAYS_LTE": f"{b} must be within {r.threshold} day(s) of reference {a}",
            "REQUIRED": f"{b} is required",
        }[r.operator]
        if r.when:
            t += f" — only when {r.when.side}.{r.when.field} {r.when.operator} {r.when.value or ''}".rstrip()
        return t

    def walk(nodes, joiner, indent):
        for i, n in enumerate(nodes):
            prefix = "  " * indent + ("" if i == 0 else f"{joiner}: ")
            if isinstance(n, RuleGroup):
                lines.append("  " * indent + f"{'Any' if n.condition == 'OR' else 'All'} of:")
                walk(n.rules, n.condition, indent + 1)
            else:
                lines.append(prefix + describe(n))

    lines.append(f"A matched record passes when {'ALL' if rs.condition == 'AND' else 'ANY'} of these hold:")
    walk(rs.rules, rs.condition, 1)
    return lines
