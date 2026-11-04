"""Autenticación JWT y autorización RBAC con la seguridad real (sin sustituir dependencias)."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import get_settings
from tests.integration.auth_helpers import (
    LOGIN_URL,
    bearer,
    login,
    make_user,
    run_bootstrap,
    sql,
    token_for,
)
from tests.integration.helpers import assert_error, ok

ME = "/api/v1/auth/me"
ROLES = "/api/v1/roles"
PERSONS = "/api/v1/persons"


# --- login -------------------------------------------------------------------------------------


def test_login_success_returns_token_user_roles_and_permissions(anon_client, session_factory):
    user = make_user(session_factory, ["role.read", "person.read"])
    result = ok(login(anon_client, user["email"], user["password"]))
    assert result["token_type"] == "bearer" and result["expires_in"] == 3600
    assert result["user"]["permissions"] == ["person.read", "role.read"]
    assert result["user"]["email"] == user["email"] and len(result["user"]["roles"]) == 1
    assert "password" not in str(result).lower() and "$argon2" not in str(result)
    payload = jwt.decode(result["access_token"], get_settings().jwt_secret_key, algorithms=["HS256"])
    assert payload["sub"] == str(user["person_id"]) and payload["sid"] == user["staff_id"]


def test_login_is_case_insensitive_for_the_email(anon_client, session_factory):
    user = make_user(session_factory)
    assert login(anon_client, user["email"].upper(), user["password"]).status_code == 200


def test_login_failures_return_the_same_generic_401(anon_client, session_factory):
    user = make_user(session_factory)
    wrong_password = assert_error(login(anon_client, user["email"], "incorrecta"), 401)
    unknown_user = assert_error(login(anon_client, "nadie@clinica.com", "lo-que-sea"), 401)
    assert wrong_password["message"] == unknown_user["message"] == "Credenciales inválidas"
    response = login(anon_client, "nadie@clinica.com", "x")
    assert response.headers["www-authenticate"] == "Bearer"


def test_person_without_staff_profile_cannot_login(anon_client, session_factory):
    from app.modules.auth.services.password_service import hash_password
    from app.modules.persons.services.person_service import PersonService

    with session_factory() as session:
        PersonService(session).create(
            {"first_name": "Paciente", "last_name": "Solo", "email": "paciente@clinica.com", "password_hash": hash_password("clave-1")}
        )
    assert_error(login(anon_client, "paciente@clinica.com", "clave-1"), 401)


def test_person_without_password_cannot_login(anon_client, session_factory):
    user = make_user(session_factory)
    sql(session_factory, "UPDATE person SET password_hash=NULL WHERE id=:id", id=user["person_id"])
    assert_error(login(anon_client, user["email"], user["password"]), 401)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE person SET is_active=0 WHERE id=:id",  # persona inactiva
        "UPDATE staff_member SET is_active=0 WHERE person_id=:id",  # trabajador inactivo
        "UPDATE staff_member SET employment_status='terminated' WHERE person_id=:id",
    ],
)
def test_inactive_person_or_staff_cannot_login(anon_client, session_factory, statement):
    user = make_user(session_factory)
    sql(session_factory, statement, id=user["person_id"])
    assert_error(login(anon_client, user["email"], user["password"]), 401)


@pytest.mark.parametrize(
    "body", [{}, {"email": "x@y.com"}, {"password": "x"}, {"email": "no-es-email", "password": "x"},
             {"email": "a@b.com", "password": ""}, {"email": "a@b.com", "password": "x", "extra": 1}],
)  # fmt: skip
def test_login_validation(anon_client, body):
    assert_error(anon_client.post(LOGIN_URL, json=body), 422)


# --- /auth/me y /auth/logout --------------------------------------------------------------------


def test_me_returns_the_authenticated_user(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    token = token_for(anon_client, user["email"], user["password"])
    me = ok(anon_client.get(ME, headers=bearer(token)))
    assert (me["person_id"], me["staff_member_id"]) == (user["person_id"], user["staff_id"])
    assert (me["first_name"], me["last_name"], me["email"]) == ("Ana", "Pérez", user["email"])
    assert me["permissions"] == ["role.read"] and "password_hash" not in me


def test_logout_requires_authentication_and_acknowledges(anon_client, session_factory):
    assert_error(anon_client.post("/api/v1/auth/logout"), 401)
    user = make_user(session_factory)
    token = token_for(anon_client, user["email"], user["password"])
    assert ok(anon_client.post("/api/v1/auth/logout", headers=bearer(token)))["logged_out"] is True


# --- JWT inválido -------------------------------------------------------------------------------


def _token(person_id: int, **overrides) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": str(person_id), "iat": now, "exp": now + timedelta(minutes=5), **overrides}
    return jwt.encode(claims, get_settings().jwt_secret_key, algorithm="HS256")


def test_missing_malformed_expired_and_forged_tokens_are_401(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    assert_error(anon_client.get(ROLES), 401)  # sin token
    assert_error(anon_client.get(ROLES, headers={"Authorization": "Basic abc"}), 401)  # esquema distinto
    assert_error(anon_client.get(ROLES, headers=bearer("basura")), 401)
    expired = _token(user["person_id"], exp=datetime.now(timezone.utc) - timedelta(seconds=5))
    assert_error(anon_client.get(ROLES, headers=bearer(expired)), 401)
    forged = jwt.encode({"sub": str(user["person_id"]), "iat": datetime.now(timezone.utc), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, "otra-clave-muy-larga-de-mas-de-32-caracteres", algorithm="HS256")
    assert_error(anon_client.get(ROLES, headers=bearer(forged)), 401)
    assert anon_client.get(ROLES, headers=bearer(_token(user["person_id"]))).status_code == 200
    assert_error(anon_client.get(ROLES, headers=bearer(_token(999_999))), 401)  # persona inexistente


def test_deactivating_the_account_invalidates_existing_tokens(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    token = token_for(anon_client, user["email"], user["password"])
    assert anon_client.get(ROLES, headers=bearer(token)).status_code == 200
    sql(session_factory, "UPDATE person SET is_active=0 WHERE id=:id", id=user["person_id"])
    assert_error(anon_client.get(ROLES, headers=bearer(token)), 401)
    sql(session_factory, "UPDATE person SET is_active=1 WHERE id=:id", id=user["person_id"])
    sql(session_factory, "UPDATE staff_member SET is_active=0 WHERE id=:id", id=user["staff_id"])
    assert_error(anon_client.get(ROLES, headers=bearer(token)), 401)


# --- autorización -------------------------------------------------------------------------------


def test_permission_is_required_403_and_granted(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    assert anon_client.get(ROLES, headers=headers).status_code == 200
    assert_error(anon_client.post(ROLES, json={"name": "nuevo"}, headers=headers), 403)  # falta role.create
    assert_error(anon_client.get(PERSONS, headers=headers), 403)


def test_user_without_roles_gets_403_everywhere_but_can_see_itself(anon_client, session_factory):
    user = make_user(session_factory)
    sql(session_factory, "DELETE FROM staff_role WHERE staff_member_id=:id", id=user["staff_id"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    assert_error(anon_client.get(ROLES, headers=headers), 403)
    assert ok(anon_client.get(ME, headers=headers))["permissions"] == []


def test_permissions_are_the_union_of_all_active_roles(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    other = make_user(session_factory, ["person.read", "role.read"])  # rol con un permiso repetido
    sql(session_factory, "INSERT INTO staff_role (staff_member_id, role_id) VALUES (:s, :r)", s=user["staff_id"], r=other["role_id"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    assert ok(anon_client.get(ME, headers=headers))["permissions"] == ["person.read", "role.read"]
    assert anon_client.get(PERSONS, headers=headers).status_code == 200


def test_inactive_role_grants_nothing_and_changes_apply_immediately(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    assert anon_client.get(ROLES, headers=headers).status_code == 200
    sql(session_factory, "UPDATE role SET is_active=0 WHERE id=:id", id=user["role_id"])
    assert_error(anon_client.get(ROLES, headers=headers), 403)  # mismo token, sin esperar a que expire
    assert ok(anon_client.get(ME, headers=headers))["roles"] == []
    sql(session_factory, "UPDATE role SET is_active=1 WHERE id=:id", id=user["role_id"])
    assert anon_client.get(ROLES, headers=headers).status_code == 200


def test_inactive_permission_grants_nothing(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    sql(session_factory, "UPDATE permission SET is_active=0 WHERE id=:id", id=user["permission_ids"]["role.read"])
    assert_error(anon_client.get(ROLES, headers=headers), 403)


def test_removing_a_role_or_a_permission_assignment_is_reflected_in_the_next_request(anon_client, session_factory):
    user = make_user(session_factory, ["role.read"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    sql(session_factory, "DELETE FROM role_permission WHERE role_id=:id", id=user["role_id"])
    assert_error(anon_client.get(ROLES, headers=headers), 403)
    sql(session_factory, "INSERT INTO role_permission (role_id, permission_id) VALUES (:r, :p)", r=user["role_id"], p=user["permission_ids"]["role.read"])
    assert anon_client.get(ROLES, headers=headers).status_code == 200
    sql(session_factory, "DELETE FROM staff_role WHERE staff_member_id=:id", id=user["staff_id"])
    assert_error(anon_client.get(ROLES, headers=headers), 403)


def test_authorization_errors_use_the_common_envelope_and_do_not_leak(anon_client, session_factory):
    user = make_user(session_factory)
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    body = assert_error(anon_client.get(ROLES, headers=headers), 403)
    assert body["message"] == "No tiene permiso para realizar esta operación" and "role.read" not in str(body)


def test_openapi_declares_bearer_security_and_the_required_permission(anon_client):
    spec = anon_client.get("/openapi.json").json()
    assert spec["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    operation = spec["paths"]["/api/v1/roles"]["post"]
    assert {"HTTPBearer": ["role.create"]} in operation["security"]
    assert "security" not in spec["paths"]["/api/v1/auth/login"]["post"]
    assert {"401", "403"} <= set(operation["responses"])
    cors = anon_client.options(ROLES, headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
    assert cors.status_code == 200 and "authorization" in cors.headers["access-control-allow-headers"].lower()
