"""Bootstrap del administrador y sincronización del catálogo de permisos (idempotentes)."""

from sqlalchemy import text

from app.modules.auth.auth_permission_catalog import ADMIN_ROLE_NAME, PERMISSION_CATALOG
from tests.integration.auth_helpers import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    admin_headers,
    login,
    make_user,
    run_bootstrap,
    sql,
)
from tests.integration.helpers import assert_error, ok


def count(session_factory, table: str, where: str = "1=1") -> int:
    with session_factory() as session:
        return session.execute(text(f"SELECT COUNT(*) FROM {table} WHERE {where}")).scalar_one()


def test_bootstrap_creates_admin_role_permissions_and_user(session_factory):
    run_bootstrap(session_factory)
    assert count(session_factory, "role", f"name='{ADMIN_ROLE_NAME}' AND is_active=1") == 1
    assert count(session_factory, "permission") == len(PERMISSION_CATALOG)
    assert count(session_factory, "role_permission") == len(PERMISSION_CATALOG)
    assert count(session_factory, "person", f"email='{ADMIN_EMAIL}'") == 1
    assert count(session_factory, "staff_member") == 1 and count(session_factory, "staff_role") == 1
    with session_factory() as session:
        stored = session.execute(text("SELECT password_hash FROM person WHERE email=:e"), {"e": ADMIN_EMAIL}).scalar_one()
    assert stored.startswith("$argon2id$") and ADMIN_PASSWORD not in stored


def test_bootstrap_is_idempotent_and_keeps_a_changed_password(anon_client, session_factory):
    run_bootstrap(session_factory)
    sql(session_factory, "UPDATE person SET password_hash=:h WHERE email=:e", h="cambiada", e=ADMIN_EMAIL)
    run_bootstrap(session_factory)
    run_bootstrap(session_factory)
    for table, expected in (("role", 1), ("permission", len(PERMISSION_CATALOG)), ("role_permission", len(PERMISSION_CATALOG)),
                            ("person", 1), ("staff_member", 1), ("staff_role", 1)):  # fmt: skip
        assert count(session_factory, table) == expected, table
    with session_factory() as session:
        assert session.execute(text("SELECT password_hash FROM person WHERE email=:e"), {"e": ADMIN_EMAIL}).scalar_one() == "cambiada"


def test_admin_logs_in_with_the_initial_credentials_and_has_every_permission(anon_client, session_factory):
    run_bootstrap(session_factory)
    result = ok(login(anon_client, ADMIN_EMAIL, ADMIN_PASSWORD))
    assert result["user"]["roles"] == [ADMIN_ROLE_NAME]
    assert result["user"]["permissions"] == sorted(PERMISSION_CATALOG)
    assert_error(login(anon_client, ADMIN_EMAIL, "otra"), 401)


def test_admin_reaches_administrative_and_functional_modules(anon_client, session_factory):
    headers = admin_headers(anon_client, session_factory)
    assert ok(anon_client.get("/api/v1/roles", headers=headers))["total"] == 1
    assert ok(anon_client.get("/api/v1/permissions", headers=headers))["total"] == len(PERMISSION_CATALOG)
    assert anon_client.get("/api/v1/staff", headers=headers).status_code == 200
    person = ok(anon_client.post("/api/v1/persons", json={"first_name": "Paula", "last_name": "Díaz"}, headers=headers), 201)
    assert ok(anon_client.post("/api/v1/patients", json={"person_id": person["id"]}, headers=headers), 201)["id"]
    assert anon_client.get("/api/v1/appointments", headers=headers).status_code == 200
    assert anon_client.get("/api/v1/conversations", headers=headers).status_code == 200


def test_admin_has_no_bypass_removing_a_permission_removes_the_access(anon_client, session_factory):
    headers = admin_headers(anon_client, session_factory)
    role_id = ok(anon_client.get("/api/v1/roles", headers=headers))["items"][0]["id"]
    permission_id = ok(anon_client.get("/api/v1/permissions", params={"name": "clinic.read"}, headers=headers))["items"][0]["id"]
    assert anon_client.get("/api/v1/clinics", headers=headers).status_code == 200
    ok(anon_client.delete(f"/api/v1/roles/{role_id}/permissions/{permission_id}", headers=headers))
    assert_error(anon_client.get("/api/v1/clinics", headers=headers), 403)  # el rol admin no se salta el RBAC
    run_bootstrap(session_factory)  # el bootstrap vuelve a asociar los permisos activos
    assert anon_client.get("/api/v1/clinics", headers=headers).status_code == 200


def test_new_catalog_permissions_are_added_to_admin_without_touching_other_roles(session_factory, monkeypatch):
    other = make_user(session_factory, ["role.read"])
    run_bootstrap(session_factory)
    other_links = count(session_factory, "role_permission", f"role_id={other['role_id']}")
    monkeypatch.setitem(PERMISSION_CATALOG, "report.read", "Consultar reportes")
    run_bootstrap(session_factory)
    assert count(session_factory, "permission", "name='report.read'") == 1
    assert count(session_factory, "role_permission") == len(PERMISSION_CATALOG) + other_links
    assert count(session_factory, "role_permission", f"role_id={other['role_id']}") == other_links


def test_sync_updates_descriptions_but_does_not_reactivate_permissions(session_factory):
    run_bootstrap(session_factory)
    sql(session_factory, "UPDATE permission SET description='vieja', is_active=0 WHERE name='clinic.read'")
    run_bootstrap(session_factory)
    with session_factory() as session:
        row = session.execute(text("SELECT description, is_active FROM permission WHERE name='clinic.read'")).one()
    assert row[0] == PERMISSION_CATALOG["clinic.read"] and not row[1]


def test_bootstrap_reuses_an_existing_admin_role_and_person(session_factory):
    sql(session_factory, "INSERT INTO role (name, is_active) VALUES ('admin', 1)")
    sql(session_factory, "INSERT INTO person (first_name, last_name, email, is_active) VALUES ('Ya', 'Existe', :e, 1)", e=ADMIN_EMAIL)
    run_bootstrap(session_factory)
    assert count(session_factory, "role") == 1 and count(session_factory, "person") == 1
    with session_factory() as session:
        assert session.execute(text("SELECT password_hash FROM person WHERE email=:e"), {"e": ADMIN_EMAIL}).scalar_one() is not None
    assert count(session_factory, "staff_role") == 1
