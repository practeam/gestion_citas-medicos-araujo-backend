import pytest
from pydantic import ValidationError

from app.modules.roles.schemas.role_request import (
    RoleCreateRequest,
    RoleStatusRequest,
    RoleUpdateRequest,
)


def test_name_is_stripped():
    assert RoleCreateRequest(name="  admin ").name == "admin"


@pytest.mark.parametrize("name", ["", "   "])
def test_empty_name_rejected(name):
    with pytest.raises(ValidationError):
        RoleCreateRequest(name=name)


def test_update_requires_at_least_one_field():
    with pytest.raises(ValidationError):
        RoleUpdateRequest()


def test_update_distinguishes_omitted_from_null_description():
    assert RoleUpdateRequest(name="x").model_dump(exclude_unset=True) == {"name": "x"}
    assert RoleUpdateRequest(description=None).model_dump(exclude_unset=True) == {
        "description": None
    }


def test_update_rejects_null_name():
    with pytest.raises(ValidationError):
        RoleUpdateRequest(name=None)


def test_status_is_strict_boolean():
    assert RoleStatusRequest(is_active=False).is_active is False
    with pytest.raises(ValidationError):
        RoleStatusRequest(is_active="false")
