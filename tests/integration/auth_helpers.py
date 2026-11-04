"""Utilidades de las pruebas de seguridad: usuarios reales con contraseña, roles y permisos en la base.

Los datos se crean con los servicios (no con la API) para poder usar `anon_client`, que mantiene la
seguridad real sin sustituir ninguna dependencia.
"""

from sqlalchemy import text

from app.modules.auth.auth_permission_catalog import PERMISSION_CATALOG
from app.modules.auth.services.bootstrap_service import SecurityBootstrapService
from app.modules.auth.services.password_service import hash_password
from app.modules.permissions.services.permission_service import PermissionService
from app.modules.persons.services.person_service import PersonService
from app.modules.roles.services.role_permission_service import RolePermissionService
from app.modules.roles.services.role_service import RoleService
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.services.staff_role_service import StaffRoleService
from tests.integration.helpers import ok, unique

ADMIN_EMAIL = "admin@amin.com"
ADMIN_PASSWORD = "admin123"
LOGIN_URL = "/api/v1/auth/login"


def run_bootstrap(session_factory, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD) -> None:
    with session_factory() as session:
        SecurityBootstrapService(session).run(email, password)


def login(client, email: str, password: str):
    return client.post(LOGIN_URL, json={"email": email, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def token_for(client, email: str, password: str) -> str:
    return ok(login(client, email, password))["access_token"]


def admin_headers(client, session_factory) -> dict[str, str]:
    run_bootstrap(session_factory)
    return bearer(token_for(client, ADMIN_EMAIL, ADMIN_PASSWORD))


def make_user(session_factory, permissions=(), password="clave-segura-1", **person_extra) -> dict:
    """Persona con email y contraseña, personal y un rol propio con los permisos indicados.

    Los permisos se crean si no existen (sin pasar por el bootstrap del administrador).
    """
    email = f"{unique('usuario')}@clinica.com"
    with session_factory() as session:
        person = PersonService(session).create(
            {
                "first_name": "Ana", "last_name": "Pérez", "email": email,
                "password_hash": hash_password(password), **person_extra,
            }
        )  # fmt: skip
        staff, _ = StaffMemberService(session).create(person.id, None, None)
        role = RoleService(session).create(unique("rol"), None)
        permission_ids = {}
        for name in permissions:
            permission_ids[name] = _ensure_permission(session, name)
            RolePermissionService(session).assign(role.id, permission_ids[name])
        StaffRoleService(session).assign(staff.id, role.id)
        return {
            "email": email, "password": password, "person_id": person.id, "staff_id": staff.id,
            "role_id": role.id, "permission_ids": permission_ids,
        }  # fmt: skip


def _ensure_permission(session, name: str) -> int:
    found = session.execute(text("SELECT id FROM permission WHERE name=:n"), {"n": name}).scalar()
    if found is not None:
        return found
    return PermissionService(session).create(name, PERMISSION_CATALOG.get(name)).id


def sql(session_factory, statement: str, **params) -> None:
    with session_factory() as session:
        session.execute(text(statement), params)
        session.commit()
