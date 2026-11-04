from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.modules.procedures.schemas.procedure_request import (
    ProcedureCreateRequest,
    ProcedureStatusRequest,
    ProcedureUpdateRequest,
)

VALID = {"name": "Limpieza", "base_price": "50.00", "base_duration_minutes": 30}


def test_name_is_stripped_and_required():
    assert ProcedureCreateRequest(**{**VALID, "name": "  Limpieza "}).name == "Limpieza"
    for name in ("", "   "):
        with pytest.raises(ValidationError):
            ProcedureCreateRequest(**{**VALID, "name": name})


def test_code_is_optional_normalized_and_not_blank():
    assert ProcedureCreateRequest(**VALID).code is None
    assert ProcedureCreateRequest(**VALID, code="  lmp-01 ").code == "LMP-01"
    for code in ("", "  "):
        with pytest.raises(ValidationError):
            ProcedureCreateRequest(**VALID, code=code)


@pytest.mark.parametrize("price", ["-1", "abc", "10.999", None])
def test_price_rejects_negative_invalid_and_too_many_decimals(price):
    with pytest.raises(ValidationError):
        ProcedureCreateRequest(**{**VALID, "base_price": price})


def test_price_accepts_zero_and_is_decimal():
    request = ProcedureCreateRequest(**{**VALID, "base_price": 0})
    assert request.base_price == Decimal("0")


@pytest.mark.parametrize("minutes", [0, -5, 30.5, "30", True, None])
def test_duration_must_be_positive_integer(minutes):
    with pytest.raises(ValidationError):
        ProcedureCreateRequest(**{**VALID, "base_duration_minutes": minutes})


def test_create_rejects_system_managed_fields():
    for field in ("id", "is_active", "created_at", "updated_at"):
        with pytest.raises(ValidationError):
            ProcedureCreateRequest(**VALID, **{field: 1})


def test_update_requires_a_field_and_rejects_null_required_fields():
    with pytest.raises(ValidationError):
        ProcedureUpdateRequest()
    for field in ("name", "base_price", "base_duration_minutes"):
        with pytest.raises(ValidationError):
            ProcedureUpdateRequest(**{field: None})
    assert ProcedureUpdateRequest(code=None, parent_procedure_id=None).model_dump(
        exclude_unset=True
    ) == {"code": None, "parent_procedure_id": None}


def test_status_is_strict_boolean():
    with pytest.raises(ValidationError):
        ProcedureStatusRequest(is_active="true")
