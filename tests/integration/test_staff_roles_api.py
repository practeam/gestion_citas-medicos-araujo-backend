import pytest
from sqlalchemy import inspect, text

from app.modules.staff_members.repositories.staff_role_repository import StaffRoleRepository
from tests.integration.helpers import assert_error, make_role, make_staff, ok


def url(staff_id, role_id=None):
    base = f"/api/v1/staff-members/{staff_id}/roles"
    return base if role_id is None else f"{base}/{role_id}"


def test_assign_existing_role_to_existing_staff(client):
    staff_id, role_id = make_staff(client), make_role(client, "dentist")
    response = client.post(url(staff_id), json={"role_id": role_id})
    result = ok(response, 201)
    assert result["staff_member_id"] == staff_id
    assert result["role"] == {"id": role_id, "name": "dentist", "description": None, "is_active": True}
    assert "permissions" not in result["role"]


def test_list_roles(client):
    staff_id = make_staff(client)
    a, b = make_role(client, "a"), make_role(client, "b")
    client.post(url(staff_id), json={"role_id": b})
    client.post(url(staff_id), json={"role_id": a})
    assert [r["role"]["name"] for r in ok(client.get(url(staff_id)))] == ["a", "b"]
    assert ok(client.get(url(make_staff(client)))) == []


def test_missing_ids(client):
    staff_id, role_id = make_staff(client), make_role(client)
    assert_error(client.post(url(999), json={"role_id": role_id}), 404)
    body = assert_error(client.post(url(staff_id), json={"role_id": 999}), 422)
    assert body["message"] == "El rol indicado no existe"
    assert_error(client.get(url(999)), 404)
    assert_error(client.delete(url(999, role_id)), 404)


@pytest.mark.parametrize("payload", [{}, {"role_id": 0}, {"role_id": "x"}, {"role_id": 1, "extra": 1}])
def test_invalid_payload(client, payload):
    assert_error(client.post(url(make_staff(client)), json=payload), 422)


def test_inactive_role_cannot_be_assigned(client):
    staff_id, role_id = make_staff(client), make_role(client, active=False)
    assert_error(client.post(url(staff_id), json={"role_id": role_id}), 409)
    assert ok(client.get(url(staff_id), params={"include_inactive": True})) == []


def test_duplicate_assignment_is_conflict(client):
    staff_id, role_id = make_staff(client), make_role(client)
    ok(client.post(url(staff_id), json={"role_id": role_id}), 201)
    assert_error(client.post(url(staff_id), json={"role_id": role_id}), 409)
    assert len(ok(client.get(url(staff_id)))) == 1


def test_concurrent_duplicate_is_resolved_by_composite_primary_key(client, monkeypatch):
    """Simula la carrera: la comprobación previa no ve la fila, pero la PK compuesta la rechaza."""
    staff_id, role_id = make_staff(client), make_role(client)
    ok(client.post(url(staff_id), json={"role_id": role_id}), 201)
    monkeypatch.setattr(StaffRoleRepository, "get", lambda self, s, r: None)
    assert_error(client.post(url(staff_id), json={"role_id": role_id}), 409)


def test_remove_assignment_keeps_staff_and_role(client):
    staff_id, role_id = make_staff(client), make_role(client)
    client.post(url(staff_id), json={"role_id": role_id})
    removed = ok(client.delete(url(staff_id, role_id)))
    assert removed["role"]["id"] == role_id
    assert ok(client.get(url(staff_id))) == []
    assert client.get(f"/api/v1/roles/{role_id}").status_code == 200
    assert client.get(f"/api/v1/staff/{staff_id}").status_code == 200
    assert_error(client.delete(url(staff_id, role_id)), 404)


def test_inactive_role_is_hidden_by_default_but_visible_for_audit(client):
    staff_id, role_id = make_staff(client), make_role(client)
    client.post(url(staff_id), json={"role_id": role_id})
    client.patch(f"/api/v1/roles/{role_id}/status", json={"is_active": False})
    assert ok(client.get(url(staff_id))) == []
    audit = ok(client.get(url(staff_id), params={"include_inactive": True}))
    assert [r["role"]["is_active"] for r in audit] == [False]


def test_assignment_is_not_blocked_by_person_or_employment_status(client):
    staff_id = make_staff(client)
    with_inactive_person = client.get(f"/api/v1/staff/{staff_id}").json()["data"]["result"]["person_id"]
    client.patch(f"/api/v1/persons/{with_inactive_person}/status", json={"is_active": False})
    assert client.post(url(staff_id), json={"role_id": make_role(client)}).status_code == 201


def test_staff_role_table_has_no_extra_columns(session_factory):
    with session_factory() as session:
        columns = {c["name"] for c in inspect(session.bind).get_columns("staff_role")}
    assert columns == {"staff_member_id", "role_id"}


def test_staff_patch_cannot_change_roles(client):
    staff_id = make_staff(client)
    assert_error(client.patch(f"/api/v1/staff/{staff_id}", json={"roles": [1]}), 422)


def test_registering_staff_assigns_no_role(client, session_factory):
    make_staff(client)
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM staff_role")).scalar() == 0
