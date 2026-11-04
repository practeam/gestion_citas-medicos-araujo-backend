"""API pública del módulo de seguridad: los demás módulos solo importan de aquí.

    from app.modules.auth.auth_dependencies import get_current_user, require_permission

    @router.post("", dependencies=[require_permission("patient.create")])

`require_permission` ya devuelve la dependencia (un `Security` de FastAPI): no se envuelve en `Depends`.
Los permisos viajan como *scopes* de seguridad, así OpenAPI documenta qué permiso exige cada operación.
"""

import logging

from fastapi import Depends, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, SecurityScopes
from sqlalchemy.orm import Session

from app.modules.auth.auth_exceptions import MissingTokenError, PermissionDeniedError
from app.modules.auth.services.auth_service import AuthenticatedUser, AuthService
from app.shared.database.session import get_db

logger = logging.getLogger(__name__)

# `auto_error=False`: la ausencia de token se traduce a nuestro 401 con el envoltorio común.
bearer_scheme = HTTPBearer(auto_error=False, description="JWT de acceso obtenido en `POST /auth/login`")


def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(db)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser:
    """Identifica y valida al usuario autenticado (401 si no hay token válido o la cuenta no está activa)."""
    if credentials is None:
        raise MissingTokenError()
    return service.authenticate(credentials.credentials)


def _deny(user: AuthenticatedUser, required: list[str]) -> PermissionDeniedError:
    logger.warning(
        "Access denied",
        extra={"event": "auth.access_denied", "person_id": user.person_id, "required_permissions": required},
    )
    return PermissionDeniedError()


def _authorize_all(
    security_scopes: SecurityScopes, user: AuthenticatedUser = Depends(get_current_user)
) -> AuthenticatedUser:
    if not all(user.has_permission(name) for name in security_scopes.scopes):
        raise _deny(user, security_scopes.scopes)
    return user


def _authorize_any(
    security_scopes: SecurityScopes, user: AuthenticatedUser = Depends(get_current_user)
) -> AuthenticatedUser:
    if not any(user.has_permission(name) for name in security_scopes.scopes):
        raise _deny(user, security_scopes.scopes)
    return user


def require_permission(permission: str):
    """401 sin identidad válida; 403 si el usuario no tiene el permiso."""
    return Security(_authorize_all, scopes=[permission])


def require_all_permissions(*permissions: str):
    return Security(_authorize_all, scopes=list(permissions))


def require_any_permission(*permissions: str):
    return Security(_authorize_any, scopes=list(permissions))
