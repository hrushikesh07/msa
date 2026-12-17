import pytest
from pydantic import ValidationError

from app.models import RuleSet

BASE = {"ruleName": "x", "match": {"fields": [{"referenceField": "a", "inputField": "b"}]}}


def test_unknown_operator_rejected():
    with pytest.raises(ValidationError):
        RuleSet.model_validate({**BASE, "rules": [{"referenceField": "a", "inputField": "b", "operator": "EVAL"}]})


def test_extra_keys_rejected():
    with pytest.raises(ValidationError):
        RuleSet.model_validate({**BASE, "rules": [{"referenceField": "a", "inputField": "b", "operator": "EQUALS",
                                                   "code": "__import__('os')"}]})


def test_threshold_required():
    with pytest.raises(ValidationError):
        RuleSet.model_validate({**BASE, "rules": [{"referenceField": "a", "inputField": "b",
                                                   "operator": "PERCENT_DIFFERENCE_LTE"}]})
