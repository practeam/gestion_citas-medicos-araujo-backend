from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.special_conditions.models.special_condition_model import SpecialCondition
from app.shared.pagination.page import SortOrder

SORTABLE = {
    "id": SpecialCondition.id,
    "name": SpecialCondition.name,
    "created_at": SpecialCondition.created_at,
}


class SpecialConditionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, special_condition_id: int) -> SpecialCondition | None:
        return self._session.get(SpecialCondition, special_condition_id)

    def find_by_name(self, name: str, exclude_id: int | None = None) -> SpecialCondition | None:
        """Busca por nombre sin distinguir mayúsculas de minúsculas."""
        statement = select(SpecialCondition).where(
            func.lower(SpecialCondition.name) == name.lower()
        )
        if exclude_id is not None:
            statement = statement.where(SpecialCondition.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, special_condition: SpecialCondition) -> None:
        self._session.add(special_condition)
        self._session.flush()

    def list(
        self,
        name: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[SpecialCondition], int]:
        statement = select(SpecialCondition)
        if name is not None:
            statement = statement.where(
                func.lower(SpecialCondition.name).contains(name.lower(), autoescape=True)
            )
        if is_active is not None:
            statement = statement.where(SpecialCondition.is_active == is_active)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(direction, SpecialCondition.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
