import pytest
from pydantic import ValidationError

from app.modules.permissions.schemas.permission_request import (
    PermissionCreateRequest,
    PermissionStatusRequest,
    PermissionUpdateRequest,
)


@pytest.mark.parametrize(
    "name", ["permission_create", "permission_update", "person", "person.create", "appointment.cancel", "schedule.manage", "a.b.c", "role_x.manage_all"]
)
def test_valid_names(name):
    assert PermissionCreateRequest(name=name).name == name


def test_name_outer_spaces_are_stripped():
    assert PermissionCreateRequest(name="  person.read ").name == "person.read"


@pytest.mark.parametrize(
    "name",
    ["", "   ", "Person.create", "Permission_create", "permission-create", "_create", "person.Create", "person..create", ".create",
     "person.", "1person.create", "person.create-all", "person create", "persona.crear!"],
)  # fmt: skip
def test_invalid_names(name):
    with pytest.raises(ValidationError):
        PermissionCreateRequest(name=name)


def test_name_max_length():
    PermissionCreateRequest(name="a." + "b" * 118)
    with pytest.raises(ValidationError):
        PermissionCreateRequest(name="a." + "b" * 119)


def test_update_only_accepts_description():
    assert PermissionUpdateRequest(description="x").description == "x"
    assert PermissionUpdateRequest(description=None).description is None
    with pytest.raises(ValidationError):
        PermissionUpdateRequest()
    with pytest.raises(ValidationError):
        PermissionUpdateRequest(description="x", name="person.read")


def test_status_is_strict_boolean():
    with pytest.raises(ValidationError):
        PermissionStatusRequest(is_active="true")
