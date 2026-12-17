"""Prompt-to-plan transformation service. The LLM proposes typed operations; pandas executes an allow-listed plan."""
from __future__ import annotations

import json
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.services.llm import SYSTEM_GUARD
from app.config import settings


class Operation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['rename_column', 'uppercase', 'lowercase', 'trim', 'remove_duplicates', 'drop_column', 'add_column', 'replace_value', 'date_format']
    column: str | None = None
    newName: str | None = None
    value: str | None = None
    oldValue: str | None = None
    newValue: str | None = None
    subset: list[str] = Field(default_factory=list)
    dateFormat: str | None = None
    reason: str = Field(default='', max_length=500)


class TransformPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    summary: str
    operations: list[Operation] = Field(min_length=1, max_length=30)
    warnings: list[str] = Field(default_factory=list)


PLAN_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'summary': {'type': 'string'},
        'operations': {'type': 'array', 'minItems': 1, 'maxItems': 30, 'items': {
            'type': 'object', 'additionalProperties': False,
            'properties': {
                'action': {'type': 'string', 'enum': ['rename_column','uppercase','lowercase','trim','remove_duplicates','drop_column','add_column','replace_value','date_format']},
                'column': {'type': ['string','null']}, 'newName': {'type': ['string','null']},
                'value': {'type': ['string','null']}, 'oldValue': {'type': ['string','null']},
                'newValue': {'type': ['string','null']}, 'subset': {'type': 'array','items': {'type':'string'}},
                'dateFormat': {'type': ['string','null']}, 'reason': {'type':'string'}
            }, 'required': ['action','column','newName','value','oldValue','newValue','subset','dateFormat','reason']
        }}, 'warnings': {'type':'array','items':{'type':'string'}}
    }, 'required': ['summary','operations','warnings']
}


async def create_plan(llm, prompt: str, columns: list[str], sample: list[dict]) -> TransformPlan:
    if not llm:
        raise ValueError('No LLM provider is configured. Set DVC_LLM_PROVIDER=ollama and configure Ollama to generate transformation plans.')
    system = SYSTEM_GUARD + " You convert user requests into safe data-frame transformation plans. Use only the allowed actions and exact column names. Never invent columns. For add_column use column as the new column name and value as its constant value. For remove_duplicates use subset or an empty subset for all columns. For date_format use dateFormat as a Python strftime format. Return only schema-conforming JSON."
    sample_context = json.dumps(sample[:5], default=str) if settings.llm_send_samples else "[not shared: sample values are disabled by configuration]"
    user = f"<data>Columns: {json.dumps(columns)}\nSample rows: {sample_context}</data>\nUser request: {prompt}"
    raw = await llm.generate_structured_output(system, user, PLAN_SCHEMA)
    try:
        plan = TransformPlan.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(f'AI returned an invalid transformation plan: {exc}')
    validate_plan(plan, columns)
    return plan


def validate_plan(plan: TransformPlan, columns: list[str]):
    known = set(columns)
    for op in plan.operations:
        if op.action in {'uppercase','lowercase','trim','drop_column','replace_value','date_format'} and op.column not in known:
            raise ValueError(f"Column '{op.column}' does not exist in the uploaded file")
        if op.action == 'rename_column':
            if op.column not in known or not op.newName:
                raise ValueError('Rename requires an existing column and a newName')
            if op.newName in known and op.newName != op.column:
                raise ValueError(f"Column '{op.newName}' already exists")
        if op.action == 'add_column' and (not op.column or op.column in known):
            raise ValueError(f"New column name '{op.column}' is missing or already exists")
        if op.action == 'replace_value' and (op.oldValue is None or op.newValue is None):
            raise ValueError('Replace value requires oldValue and newValue')
        if op.action == 'remove_duplicates' and any(c not in known for c in op.subset):
            raise ValueError('Duplicate subset contains an unknown column')


def execute(df: pd.DataFrame, plan: TransformPlan) -> tuple[pd.DataFrame, list[dict]]:
    out = df.copy(deep=True)
    changes = []
    validate_plan(plan, list(out.columns))
    for op in plan.operations:
        before_rows, before_cols = len(out), list(out.columns)
        changed = 0
        if op.action == 'uppercase':
            old = out[op.column].copy(); out[op.column] = out[op.column].astype(str).str.upper(); changed = int((old != out[op.column]).sum())
        elif op.action == 'lowercase':
            old = out[op.column].copy(); out[op.column] = out[op.column].astype(str).str.lower(); changed = int((old != out[op.column]).sum())
        elif op.action == 'trim':
            old = out[op.column].copy(); out[op.column] = out[op.column].astype(str).str.strip(); changed = int((old != out[op.column]).sum())
        elif op.action == 'rename_column':
            out = out.rename(columns={op.column: op.newName}); changed = 1
        elif op.action == 'drop_column':
            out = out.drop(columns=[op.column]); changed = before_rows
        elif op.action == 'add_column':
            out[op.column] = op.value or ''; changed = before_rows
        elif op.action == 'replace_value':
            mask = out[op.column].astype(str) == op.oldValue
            changed = int(mask.sum()); out.loc[mask, op.column] = op.newValue
        elif op.action == 'date_format':
            parsed = pd.to_datetime(out[op.column], errors='coerce')
            changed = int(parsed.notna().sum()); out[op.column] = parsed.dt.strftime(op.dateFormat or '%Y-%m-%d').fillna('')
        elif op.action == 'remove_duplicates':
            out = out.drop_duplicates(subset=op.subset or None, keep='first').reset_index(drop=True)
            changed = before_rows - len(out)
        changes.append({'action': op.action, 'column': op.column, 'reason': op.reason, 'affected': changed,
                        'rowsBefore': before_rows, 'rowsAfter': len(out), 'columnsBefore': before_cols, 'columnsAfter': list(out.columns)})
    return out, changes
