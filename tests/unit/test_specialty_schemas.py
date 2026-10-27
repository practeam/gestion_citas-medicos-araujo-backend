import pytest
from pydantic import ValidationError

from app.modules.specialties.schemas.specialty_request import (
    SpecialtyCreateRequest,
    SpecialtyStatusRequest,
    SpecialtyUpdateRequest,
)


def test_name_is_stripped_and_required():
    assert SpecialtyCreateRequest(name="  Ortodoncia ").name == "Ortodoncia"
    for name in ("", "  "):
        with pytest.raises(ValidationError):
            SpecialtyCreateRequest(name=name)


def test_update_requires_a_field_and_rejects_null_name():
    with pytest.raises(ValidationError):
        SpecialtyUpdateRequest()
    with pytest.raises(ValidationError):
        SpecialtyUpdateRequest(name=None)
    assert SpecialtyUpdateRequest(description=None).model_dump(exclude_unset=True) == {
        "description": None
    }


def test_status_is_strict_boolean():
    with pytest.raises(ValidationError):
        SpecialtyStatusRequest(is_active="true")
