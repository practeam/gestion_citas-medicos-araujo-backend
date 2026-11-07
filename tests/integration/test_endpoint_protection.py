"""Protección integral: ningún endpoint privado puede ejecutarse sin JWT ni sin su permiso.

La matriz sale de OpenAPI: cada operación declara los permisos que exige como *scopes* de seguridad.
"""

import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.auth.auth_permission_catalog import PERMISSION_CATALOG
from tests.integration.auth_helpers import bearer, make_user, token_for
from tests.integration.helpers import assert_error

# Públicos: el login y el webhook de Meta, que se autentica con su verify token y la firma de la solicitud.
PUBLIC = {
    ("post", "/api/v1/auth/login"),
    ("get", "/api/v1/webhooks/whatsapp"),
    ("post", "/api/v1/webhooks/whatsapp"),
}
AUTHENTICATED_ONLY = {("get", "/api/v1/auth/me"), ("post", "/api/v1/auth/logout")}  # JWT sin permiso de negocio
METHODS = {"get", "post", "put", "patch", "delete"}


def operations() -> list[tuple[str, str, list[str] | None]]:
    """(método, ruta, permisos exigidos o None si la operación no declara seguridad)."""
    result = []
    for path, item in app.openapi()["paths"].items():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            scopes = sorted({s for requirement in operation.get("security", []) for v in requirement.values() for s in v})
            result.append((method, path, scopes if operation.get("security") else None))
    return result


ALL = operations()
PRIVATE = [(m, p, s) for m, p, s in ALL if (m, p) not in PUBLIC]


def test_the_only_public_endpoints_are_login_and_the_meta_webhook():
    assert {(m, p) for m, p, scopes in ALL if scopes is None} == PUBLIC


def test_every_private_endpoint_declares_a_catalog_permission():
    for method, path, scopes in PRIVATE:
        if (method, path) in AUTHENTICATED_ONLY:
            assert scopes == [], (method, path)
            continue
        assert scopes, f"{method.upper()} {path} no exige ningún permiso"
        assert set(scopes) <= set(PERMISSION_CATALOG), (method, path, scopes)


def test_the_catalog_has_no_unused_permissions_and_follows_the_naming_convention():
    used = {s for _, _, scopes in PRIVATE for s in scopes}
    assert used == set(PERMISSION_CATALOG)
    assert all(name.count(".") == 1 for name in PERMISSION_CATALOG)
    assert len(ALL) >= 100


def _call(client: TestClient, method: str, path: str, headers=None):
    url = re.sub(r"\{[^}]+\}", "1", path)  # parámetros de ruta ficticios
    kwargs = {"json": {}} if method in {"post", "put", "patch"} else {}
    return client.request(method.upper(), url, headers=headers, **kwargs)


@pytest.mark.parametrize(("method", "path", "scopes"), PRIVATE, ids=[f"{m.upper()} {p}" for m, p, _ in PRIVATE])
def test_private_endpoint_requires_a_token(anon_client, method, path, scopes):
    assert_error(_call(anon_client, method, path), 401)
    assert_error(_call(anon_client, method, path, bearer("token-invalido")), 401)


def test_every_permissioned_endpoint_returns_403_without_its_permission(anon_client, session_factory):
    user = make_user(session_factory)  # autenticado, sin ningún permiso
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    for method, path, scopes in PRIVATE:
        if (method, path) in AUTHENTICATED_ONLY:
            continue
        assert_error(_call(anon_client, method, path, headers), 403)


def test_a_permission_only_opens_the_endpoints_that_require_it(anon_client, session_factory):
    """Con `clinic.read` solo pasan las operaciones que exigen exactamente ese permiso."""
    user = make_user(session_factory, ["clinic.read"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    for method, path, scopes in PRIVATE:
        if (method, path) in AUTHENTICATED_ONLY:
            continue
        status = _call(anon_client, method, path, headers).status_code
        if scopes == ["clinic.read"]:
            assert status != 403, (method, path)
        else:
            assert status == 403, (method, path)
