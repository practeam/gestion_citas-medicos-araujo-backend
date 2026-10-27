import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.permissions.models.permission_model import Permission
from app.modules.permissions.permission_exceptions import PermissionNotFoundError
from app.modules.permissions.services.permission_service import PermissionService
from app.modules.roles.models.role_model import Role
from app.modules.roles.models.role_permission_model import RolePermission
from app.modules.roles.repositories.role_permission_repository import RolePermissionRepository
from app.modules.roles.role_permission_exceptions import (
    RolePermissionAlreadyAssignedError,
    RolePermissionNotFoundError,
    RolePermissionPermissionInactiveError,
    RolePermissionPermissionNotFoundError,
    RolePermissionRoleInactiveError,
)
from app.modules.roles.services.role_service import RoleService

logger = logging.getLogger(__name__)


class RolePermissionService:
    """Administra datos: no aplica autorización (los roles/permisos inactivos se ignorarán después)."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = RolePermissionRepository(session)
        self._roles = RoleService(session)
        self._permissions = PermissionService(session)

    def list_permissions(self, role_id: int) -> list[Permission]:
        self._roles.get(role_id)
        return self._repository.list_permissions(role_id)

    def list_roles(self, permission_id: int) -> list[Role]:
        self._permissions.get(permission_id)
        return self._repository.list_roles(permission_id)

    def assign(self, role_id: int, permission_id: int) -> Permission:
        role = self._roles.get(role_id)
        try:
            permission = self._permissions.get(permission_id)
        except PermissionNotFoundError as exc:
            raise RolePermissionPermissionNotFoundError() from exc
        if not role.is_active:
            raise RolePermissionRoleInactiveError()
        if not permission.is_active:
            raise RolePermissionPermissionInactiveError()
        if self._repository.get(role_id, permission_id) is not None:
            raise RolePermissionAlreadyAssignedError()

        try:
            self._repository.add(RolePermission(role_id=role_id, permission_id=permission_id))
            self._session.commit()
        except IntegrityError as exc:  # carrera: la PK compuesta es la garantía final
            self._session.rollback()
            raise RolePermissionAlreadyAssignedError() from exc
        logger.info(
            "Permission assigned to role",
            extra={"event": "role_permission.assigned", "role_id": role_id, "permission_id": permission_id},
        )
        return permission

    def remove(self, role_id: int, permission_id: int) -> Permission:
        """Elimina solo el vínculo; el rol y el permiso se conservan (incluso si están inactivos)."""
        self._roles.get(role_id)
        permission = self._permissions.get(permission_id)
        link = self._repository.get(role_id, permission_id)
        if link is None:
            raise RolePermissionNotFoundError()
        self._repository.delete(link)
        self._session.commit()
        logger.info(
            "Permission removed from role",
            extra={"event": "role_permission.removed", "role_id": role_id, "permission_id": permission_id},
        )
        return permission
