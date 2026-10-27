from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.specialties.models.specialty_model import Specialty
from app.shared.pagination.page import SortOrder

SORTABLE = {
    "id": Specialty.id,
    "name": Specialty.name,
    "created_at": Specialty.created_at,
}


class SpecialtyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, specialty_id: int) -> Specialty | None:
        return self._session.get(Specialty, specialty_id)

    def find_by_name(self, name: str, exclude_id: int | None = None) -> Specialty | None:
        """Busca por nombre sin distinguir mayúsculas de minúsculas."""
        statement = select(Specialty).where(
            func.lower(Specialty.name) == name.lower()
        )
        if exclude_id is not None:
            statement = statement.where(Specialty.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, specialty: Specialty) -> None:
        self._session.add(specialty)
        self._session.flush()

    def list(
        self,
        name: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[Specialty], int]:
        statement = select(Specialty)
        if name is not None:
            statement = statement.where(
                func.lower(Specialty.name).contains(name.lower(), autoescape=True)
            )
        if is_active is not None:
            statement = statement.where(Specialty.is_active == is_active)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(direction, Specialty.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
