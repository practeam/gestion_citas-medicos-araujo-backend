import pytest
from pydantic import ValidationError

from app.modules.special_conditions.schemas.special_condition_request import (
    SpecialConditionCreateRequest,
    SpecialConditionStatusRequest,
    SpecialConditionUpdateRequest,
)


def test_name_is_stripped_and_required():
    assert SpecialConditionCreateRequest(name="  Diabetes ").name == "Diabetes"
    for name in ("", "  "):
        with pytest.raises(ValidationError):
            SpecialConditionCreateRequest(name=name)


def test_update_requires_a_field_and_rejects_null_name():
    with pytest.raises(ValidationError):
        SpecialConditionUpdateRequest()
    with pytest.raises(ValidationError):
        SpecialConditionUpdateRequest(name=None)
    assert SpecialConditionUpdateRequest(description=None).model_dump(exclude_unset=True) == {
        "description": None
    }


def test_status_is_strict_boolean():
    with pytest.raises(ValidationError):
        SpecialConditionStatusRequest(is_active="true")
