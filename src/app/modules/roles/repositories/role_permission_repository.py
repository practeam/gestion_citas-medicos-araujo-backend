from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.permissions.models.permission_model import Permission
from app.modules.roles.models.role_model import Role
from app.modules.roles.models.role_permission_model import RolePermission


class RolePermissionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, role_id: int, permission_id: int) -> RolePermission | None:
        return self._session.get(RolePermission, (role_id, permission_id))

    def add(self, link: RolePermission) -> None:
        self._session.add(link)
        self._session.flush()

    def delete(self, link: RolePermission) -> None:
        self._session.delete(link)
        self._session.flush()

    def list_permissions(self, role_id: int) -> list[Permission]:
        statement = (
            select(Permission)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
            .order_by(Permission.id)
        )
        return list(self._session.scalars(statement).all())

    def list_roles(self, permission_id: int) -> list[Role]:
        statement = (
            select(Role)
            .join(RolePermission, RolePermission.role_id == Role.id)
            .where(RolePermission.permission_id == permission_id)
            .order_by(Role.id)
        )
        return list(self._session.scalars(statement).all())
