from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.procedures.models.procedure_model import Procedure
from app.shared.pagination.page import SortOrder

SORTABLE = {
    "id": Procedure.id,
    "name": Procedure.name,
    "code": Procedure.code,
    "base_price": Procedure.base_price,
    "base_duration_minutes": Procedure.base_duration_minutes,
    "created_at": Procedure.created_at,
}


class ProcedureRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, procedure_id: int) -> Procedure | None:
        return self._session.get(Procedure, procedure_id)

    def find_by_name(self, name: str, exclude_id: int | None = None) -> Procedure | None:
        """Busca por nombre sin distinguir mayúsculas de minúsculas."""
        statement = select(Procedure).where(func.lower(Procedure.name) == name.lower())
        if exclude_id is not None:
            statement = statement.where(Procedure.id != exclude_id)
        return self._session.scalars(statement).first()

    def find_by_code(self, code: str, exclude_id: int | None = None) -> Procedure | None:
        statement = select(Procedure).where(func.lower(Procedure.code) == code.lower())
        if exclude_id is not None:
            statement = statement.where(Procedure.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, procedure: Procedure) -> None:
        self._session.add(procedure)
        self._session.flush()

    def list(
        self,
        search: str | None,
        is_active: bool | None,
        parent_procedure_id: int | None,
        min_price: Decimal | None,
        max_price: Decimal | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[Procedure], int]:
        statement = select(Procedure)
        if search is not None:
            term = search.lower()
            statement = statement.where(
                or_(
                    func.lower(Procedure.name).contains(term, autoescape=True),
                    func.lower(Procedure.code).contains(term, autoescape=True),
                )
            )
        if is_active is not None:
            statement = statement.where(Procedure.is_active == is_active)
        if parent_procedure_id is not None:
            statement = statement.where(Procedure.parent_procedure_id == parent_procedure_id)
        if min_price is not None:
            statement = statement.where(Procedure.base_price >= min_price)
        if max_price is not None:
            statement = statement.where(Procedure.base_price <= max_price)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(direction, Procedure.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
