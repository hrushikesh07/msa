import pandas as pd
import pytest

from app.services.transform import TransformPlan, execute, validate_plan


def test_execute_multiple_operations_without_mutating_original():
    original = pd.DataFrame({'Shipment ID': ['A1', 'A1', 'B2'], 'Country': ['india', 'usa', ' uk ']})
    plan = TransformPlan.model_validate({
        'summary': 'Clean shipment file',
        'operations': [
            {'action': 'uppercase', 'column': 'Country', 'reason': 'Standardize country'},
            {'action': 'remove_duplicates', 'subset': ['Shipment ID'], 'reason': 'Unique shipments'},
            {'action': 'add_column', 'column': 'Status', 'value': 'Pending', 'reason': 'Default status'}
        ], 'warnings': []
    })
    result, changes = execute(original, plan)
    assert len(result) == 2
    assert result.loc[0, 'Country'] == 'INDIA'
    assert result.loc[0, 'Status'] == 'Pending'
    assert len(changes) == 3
    assert len(original) == 3
    assert 'Status' not in original.columns


def test_reject_unknown_column():
    plan = TransformPlan.model_validate({'summary':'bad','operations':[{'action':'uppercase','column':'Missing'}], 'warnings':[]})
    with pytest.raises(ValueError, match='does not exist'):
        validate_plan(plan, ['Shipment ID'])


def test_reject_unknown_operation():
    with pytest.raises(Exception):
        TransformPlan.model_validate({'summary':'bad','operations':[{'action':'execute_python','column':'x'}], 'warnings':[]})
