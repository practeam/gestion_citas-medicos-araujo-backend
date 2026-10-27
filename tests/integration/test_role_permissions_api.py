import pytest
from sqlalchemy import inspect

from app.modules.roles.repositories.role_permission_repository import RolePermissionRepository
from tests.integration.helpers import assert_error, make_permission, make_role, ok


def url(role_id, permission_id=None):
    base = f"/api/v1/roles/{role_id}/permissions"
    return base if permission_id is None else f"{base}/{permission_id}"


def test_assign_permission(client):
    role_id, permission_id = make_role(client), make_permission(client, "patient.create")
    result = ok(client.post(url(role_id), json={"permission_id": permission_id}), 201)
    assert result["role_id"] == role_id
    assert result["permission"] == {
        "id": permission_id, "name": "patient.create", "description": None, "is_active": True,
    }  # fmt: skip


def test_list_permissions_and_roles_of_permission(client):
    r1, r2 = make_role(client), make_role(client)
    p1, p2 = make_permission(client, "a.read"), make_permission(client, "b.read")
    for role, perm in ((r1, p2), (r1, p1), (r2, p1)):
        client.post(url(role), json={"permission_id": perm})
    assert [x["permission"]["name"] for x in ok(client.get(url(r1)))] == ["a.read", "b.read"]
    assert [r["id"] for r in ok(client.get(f"/api/v1/permissions/{p1}/roles"))] == [r1, r2]
    assert ok(client.get(f"/api/v1/permissions/{make_permission(client)}/roles")) == []
    assert_error(client.get("/api/v1/permissions/999/roles"), 404)


def test_missing_role_or_permission(client):
    role_id, permission_id = make_role(client), make_permission(client)
    assert_error(client.post(url(999), json={"permission_id": permission_id}), 404)
    assert_error(client.post(url(role_id), json={"permission_id": 999}), 422)
    assert_error(client.get(url(999)), 404)
    assert_error(client.delete(url(999, permission_id)), 404)
    assert_error(client.delete(url(role_id, 999)), 404)


@pytest.mark.parametrize("payload", [{}, {"permission_id": 0}, {"permission_id": "x"}, {"permission_id": 1, "x": 1}])
def test_invalid_payload(client, payload):
    assert_error(client.post(url(make_role(client)), json=payload), 422)


def test_inactive_role_or_permission_is_rejected(client):
    inactive_role = make_role(client, active=False)
    inactive_permission = make_permission(client, active=False)
    active_role, active_permission = make_role(client), make_permission(client)
    assert_error(client.post(url(inactive_role), json={"permission_id": active_permission}), 409)
    assert_error(client.post(url(active_role), json={"permission_id": inactive_permission}), 409)


def test_duplicates_are_conflicts_and_pk_covers_the_race(client, monkeypatch):
    role_id, permission_id = make_role(client), make_permission(client)
    ok(client.post(url(role_id), json={"permission_id": permission_id}), 201)
    assert_error(client.post(url(role_id), json={"permission_id": permission_id}), 409)
    monkeypatch.setattr(RolePermissionRepository, "get", lambda self, r, p: None)
    assert_error(client.post(url(role_id), json={"permission_id": permission_id}), 409)


def test_remove_link_keeps_entities(client):
    role_id, permission_id = make_role(client), make_permission(client)
    client.post(url(role_id), json={"permission_id": permission_id})
    assert ok(client.delete(url(role_id, permission_id)))["permission"]["id"] == permission_id
    assert ok(client.get(url(role_id))) == []
    assert client.get(f"/api/v1/roles/{role_id}").status_code == 200
    assert client.get(f"/api/v1/permissions/{permission_id}").status_code == 200
    assert_error(client.delete(url(role_id, permission_id)), 404)


def test_deactivating_keeps_links_and_marks_them_inactive(client):
    role_id, permission_id = make_role(client), make_permission(client)
    client.post(url(role_id), json={"permission_id": permission_id})
    client.patch(f"/api/v1/permissions/{permission_id}/status", json={"is_active": False})
    assert [x["permission"]["is_active"] for x in ok(client.get(url(role_id)))] == [False]
    client.patch(f"/api/v1/roles/{role_id}/status", json={"is_active": False})
    assert len(ok(client.get(url(role_id)))) == 1  # las filas se conservan
    # Se puede retirar el vínculo aunque ambos estén inactivos.
    assert client.delete(url(role_id, permission_id)).status_code == 200


def test_relations_cannot_be_changed_through_patch(client):
    role_id, permission_id = make_role(client), make_permission(client)
    assert_error(client.patch(f"/api/v1/roles/{role_id}", json={"permissions": [permission_id]}), 422)
    assert_error(client.patch(f"/api/v1/permissions/{permission_id}", json={"roles": [role_id]}), 422)


def test_role_permission_table_has_no_extra_columns(session_factory):
    with session_factory() as session:
        columns = {c["name"] for c in inspect(session.bind).get_columns("role_permission")}
    assert columns == {"role_id", "permission_id"}
