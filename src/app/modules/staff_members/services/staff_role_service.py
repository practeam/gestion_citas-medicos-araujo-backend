import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.roles.models.role_model import Role
from app.modules.roles.role_exceptions import RoleNotFoundError
from app.modules.roles.services.role_service import RoleService
from app.modules.staff_members.models.staff_role_model import StaffRole
from app.modules.staff_members.repositories.staff_role_repository import StaffRoleRepository
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.staff_role_exceptions import (
    StaffRoleAlreadyAssignedError,
    StaffRoleNotFoundError,
    StaffRoleRoleInactiveError,
    StaffRoleRoleNotFoundError,
)

logger = logging.getLogger(__name__)


class StaffRoleService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = StaffRoleRepository(session)
        self._staff = StaffMemberService(session)
        self._roles = RoleService(session)

    def list(self, staff_member_id: int, include_inactive: bool) -> list[Role]:
        self._staff.get(staff_member_id)
        return self._repository.list_roles(staff_member_id, include_inactive)

    def assign(self, staff_member_id: int, role_id: int) -> Role:
        self._staff.get(staff_member_id)
        try:
            role = self._roles.get(role_id)
        except RoleNotFoundError as exc:
            raise StaffRoleRoleNotFoundError() from exc
        if not role.is_active:
            raise StaffRoleRoleInactiveError()
        if self._repository.get(staff_member_id, role_id) is not None:
            raise StaffRoleAlreadyAssignedError()

        try:
            self._repository.add(StaffRole(staff_member_id=staff_member_id, role_id=role_id))
            self._session.commit()
        except IntegrityError as exc:  # asignación concurrente: la PK compuesta es la garantía
            self._session.rollback()
            raise StaffRoleAlreadyAssignedError() from exc
        logger.info(
            "Role assigned to staff member",
            extra={"event": "staff_role.assigned", "staff_member_id": staff_member_id, "role_id": role_id},
        )
        return role

    def remove(self, staff_member_id: int, role_id: int) -> Role:
        """Elimina solo la fila de `staff_role`; el personal y el rol se conservan."""
        self._staff.get(staff_member_id)
        link = self._repository.get(staff_member_id, role_id)
        if link is None:
            raise StaffRoleNotFoundError()
        role = self._roles.get(role_id)
        self._repository.delete(link)
        self._session.commit()
        logger.info(
            "Role removed from staff member",
            extra={"event": "staff_role.removed", "staff_member_id": staff_member_id, "role_id": role_id},
        )
        return role
