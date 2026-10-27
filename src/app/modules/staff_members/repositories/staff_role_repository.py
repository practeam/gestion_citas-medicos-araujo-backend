from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.roles.models.role_model import Role
from app.modules.staff_members.models.staff_role_model import StaffRole


class StaffRoleRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, staff_member_id: int, role_id: int) -> StaffRole | None:
        return self._session.get(StaffRole, (staff_member_id, role_id))

    def add(self, link: StaffRole) -> None:
        self._session.add(link)
        self._session.flush()

    def delete(self, link: StaffRole) -> None:
        self._session.delete(link)
        self._session.flush()

    def list_roles(self, staff_member_id: int, include_inactive: bool) -> list[Role]:
        statement = (
            select(Role)
            .join(StaffRole, StaffRole.role_id == Role.id)
            .where(StaffRole.staff_member_id == staff_member_id)
        )
        if not include_inactive:
            statement = statement.where(Role.is_active.is_(True))
        return list(self._session.scalars(statement.order_by(Role.id)).all())
