from datetime import date, time
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session


class WeeklyScheduleRepository:
    """Acceso común a `clinic_schedule` y `staff_schedule` (mismas columnas; cambia el dueño)."""

    def __init__(self, session: Session, model: type, owner_field: str) -> None:
        self._session = session
        self._model = model
        self._owner = getattr(model, owner_field)

    def get(self, owner_id: int, schedule_id: int) -> Any | None:
        return self._session.scalars(
            select(self._model).where(self._model.id == schedule_id, self._owner == owner_id)
        ).first()

    def add(self, schedule: Any) -> None:
        self._session.add(schedule)
        self._session.flush()

    def list(
        self, owner_id: int, day_of_week: int | None, is_active: bool | None, offset: int, limit: int
    ) -> tuple[list[Any], int]:
        statement = select(self._model).where(self._owner == owner_id)
        if day_of_week is not None:
            statement = statement.where(self._model.day_of_week == day_of_week)
        if is_active is not None:
            statement = statement.where(self._model.is_active == is_active)
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(self._model.day_of_week, self._model.starts_at, self._model.id)
            .offset(offset)
            .limit(limit)
        ).all()
        return list(items), total

    def find_overlapping(
        self,
        owner_id: int,
        day_of_week: int,
        starts_at: time,
        ends_at: time,
        valid_from: date,
        valid_until: date | None,
        exclude_id: int | None,
    ) -> Any | None:
        """Otro horario activo del mismo dueño y día cuyo tramo y vigencia se intersectan."""
        model = self._model
        statement = select(model).where(
            self._owner == owner_id,
            model.is_active.is_(True),
            model.day_of_week == day_of_week,
            model.starts_at < ends_at,
            model.ends_at > starts_at,
            or_(model.valid_until.is_(None), model.valid_until >= valid_from),
        )
        if valid_until is not None:
            statement = statement.where(model.valid_from <= valid_until)
        if exclude_id is not None:
            statement = statement.where(model.id != exclude_id)
        return self._session.scalars(statement).first()
