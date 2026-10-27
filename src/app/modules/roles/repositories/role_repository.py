from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.roles.models.role_model import Role


class RoleRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, role_id: int) -> Role | None:
        return self._session.get(Role, role_id)

    def find_by_name(self, name: str, exclude_id: int | None = None) -> Role | None:
        """Busca por nombre sin distinguir mayúsculas de minúsculas."""
        statement = select(Role).where(func.lower(Role.name) == name.lower())
        if exclude_id is not None:
            statement = statement.where(Role.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, role: Role) -> None:
        self._session.add(role)
        self._session.flush()

    def list(
        self, name: str | None, is_active: bool | None, offset: int, limit: int
    ) -> tuple[list[Role], int]:
        statement = select(Role)
        if name is not None:
            statement = statement.where(
                func.lower(Role.name).contains(name.lower(), autoescape=True)
            )
        if is_active is not None:
            statement = statement.where(Role.is_active == is_active)

        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(Role.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
