from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session


class IntervalRepository:
    """Acceso común a `schedule_exception` y `schedule_override` (ambas con `starts_at`/`ends_at`)."""

    def __init__(self, session: Session, model: type) -> None:
        self._session = session
        self._model = model

    def get(self, item_id: int) -> Any | None:
        return self._session.get(self._model, item_id)

    def add(self, item: Any) -> None:
        self._session.add(item)
        self._session.flush()

    def list(
        self,
        filters: dict[str, Any],
        range_start: datetime | None,
        range_end: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Any], int]:
        """Los filtros son igualdades por columna; el rango devuelve los intervalos que lo solapan."""
        model = self._model
        statement = select(model)
        for column, value in filters.items():
            if value is not None:
                statement = statement.where(getattr(model, column) == value)
        if range_start is not None:
            statement = statement.where(model.ends_at > range_start)
        if range_end is not None:
            statement = statement.where(model.starts_at < range_end)
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(model.starts_at, model.id).offset(offset).limit(limit)
        ).all()
        return list(items), total

    def find_overlapping_active(
        self,
        clinic_id: int | None,
        staff_member_id: int | None,
        starts_at: datetime,
        ends_at: datetime,
        exclude_id: int | None,
    ) -> Any | None:
        """Otro registro activo del mismo objetivo cuyo intervalo se solapa (solo `schedule_override`)."""
        model = self._model
        statement = select(model).where(
            model.is_active.is_(True), model.starts_at < ends_at, model.ends_at > starts_at
        )
        if clinic_id is not None:
            statement = statement.where(model.clinic_id == clinic_id)
        else:
            statement = statement.where(model.staff_member_id == staff_member_id)
        if exclude_id is not None:
            statement = statement.where(model.id != exclude_id)
        return self._session.scalars(statement).first()
