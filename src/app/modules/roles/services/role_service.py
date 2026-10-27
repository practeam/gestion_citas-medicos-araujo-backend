import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.roles.models.role_model import Role
from app.modules.roles.repositories.role_repository import RoleRepository
from app.modules.roles.role_exceptions import RoleNameAlreadyExistsError, RoleNotFoundError

logger = logging.getLogger(__name__)


class RoleService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = RoleRepository(session)

    def create(self, name: str, description: str | None) -> Role:
        self._ensure_name_available(name)
        role = Role(name=name, description=description)
        self._save(role)
        logger.info("Role created", extra={"event": "role.created", "role_id": role.id})
        return role

    def get(self, role_id: int) -> Role:
        role = self._repository.get_by_id(role_id)
        if role is None:
            raise RoleNotFoundError()
        return role

    def list(
        self, name: str | None, is_active: bool | None, page: int, page_size: int
    ) -> tuple[list[Role], int]:
        return self._repository.list(name, is_active, (page - 1) * page_size, page_size)

    def update(self, role_id: int, changes: dict[str, str | None]) -> Role:
        role = self.get(role_id)
        if "name" in changes and changes["name"] is not None:
            self._ensure_name_available(changes["name"], exclude_id=role_id)
            role.name = changes["name"]
        if "description" in changes:
            role.description = changes["description"]
        self._save(role)
        logger.info("Role updated", extra={"event": "role.updated", "role_id": role.id})
        return role

    def set_status(self, role_id: int, is_active: bool) -> Role:
        role = self.get(role_id)
        role.is_active = is_active
        self._save(role)
        logger.info(
            "Role status changed",
            extra={"event": "role.status_changed", "role_id": role.id, "is_active": is_active},
        )
        return role

    def _ensure_name_available(self, name: str, exclude_id: int | None = None) -> None:
        if self._repository.find_by_name(name, exclude_id) is not None:
            raise RoleNameAlreadyExistsError()

    def _save(self, role: Role) -> None:
        """Persiste el rol; una violación de unicidad concurrente se traduce a conflicto."""
        try:
            self._repository.add(role)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise RoleNameAlreadyExistsError() from exc
