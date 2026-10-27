import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.permissions.models.permission_model import Permission
from app.modules.permissions.permission_exceptions import (
    PermissionNameAlreadyExistsError,
    PermissionNotFoundError,
)
from app.modules.permissions.repositories.permission_repository import PermissionRepository

logger = logging.getLogger(__name__)


class PermissionService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = PermissionRepository(session)

    def create(self, name: str, description: str | None) -> Permission:
        # El formato del nombre exige minúsculas, por lo que la comparación exacta es suficiente.
        if self._repository.find_by_name(name) is not None:
            raise PermissionNameAlreadyExistsError()
        permission = Permission(name=name, description=description)
        self._save(permission)
        logger.info(
            "Permission created",
            extra={"event": "permission.created", "permission_id": permission.id},
        )
        return permission

    def get(self, permission_id: int) -> Permission:
        permission = self._repository.get_by_id(permission_id)
        if permission is None:
            raise PermissionNotFoundError()
        return permission

    def list(
        self, name: str | None, is_active: bool | None, page: int, page_size: int
    ) -> tuple[list[Permission], int]:
        return self._repository.list(name, is_active, (page - 1) * page_size, page_size)

    def update_description(self, permission_id: int, description: str | None) -> Permission:
        permission = self.get(permission_id)
        permission.description = description
        self._save(permission)
        logger.info(
            "Permission updated",
            extra={"event": "permission.updated", "permission_id": permission.id},
        )
        return permission

    def set_status(self, permission_id: int, is_active: bool) -> Permission:
        permission = self.get(permission_id)
        permission.is_active = is_active
        self._save(permission)
        logger.info(
            "Permission status changed",
            extra={
                "event": "permission.status_changed",
                "permission_id": permission.id,
                "is_active": is_active,
            },
        )
        return permission

    def _save(self, permission: Permission) -> None:
        """Persiste el permiso; una violación de unicidad concurrente se traduce a conflicto."""
        try:
            self._repository.add(permission)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise PermissionNameAlreadyExistsError() from exc
