from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.permissions.models.permission_model import Permission


class PermissionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, permission_id: int) -> Permission | None:
        return self._session.get(Permission, permission_id)

    def find_by_name(self, name: str) -> Permission | None:
        return self._session.scalars(select(Permission).where(Permission.name == name)).first()

    def add(self, permission: Permission) -> None:
        self._session.add(permission)
        self._session.flush()

    def list(
        self, name: str | None, is_active: bool | None, offset: int, limit: int
    ) -> tuple[list[Permission], int]:
        statement = select(Permission)
        if name is not None:
            statement = statement.where(Permission.name.contains(name.lower(), autoescape=True))
        if is_active is not None:
            statement = statement.where(Permission.is_active == is_active)

        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(Permission.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
