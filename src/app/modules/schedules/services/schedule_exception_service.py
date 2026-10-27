import logging
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.modules.schedules.models.schedule_exception_model import ScheduleException
from app.modules.schedules.repositories.interval_repository import IntervalRepository
from app.modules.schedules.schedule_errors import InvalidScheduleError, ScheduleExceptionNotFoundError
from app.modules.schedules.services.schedule_target import ensure_single_target, ensure_target_exists

logger = logging.getLogger(__name__)

EDITABLE_FIELDS = ("clinic_id", "staff_member_id", "exception_type", "reason", "starts_at", "ends_at")


class ScheduleExceptionService:
    """Una excepción solo bloquea disponibilidad; nunca la amplía ni modifica horarios base."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = IntervalRepository(session, ScheduleException)

    def create(self, data: dict[str, Any]) -> ScheduleException:
        ensure_target_exists(self._session, data["clinic_id"], data["staff_member_id"])
        item = ScheduleException(**data)
        self._save(item)
        logger.info("Schedule exception created", extra={"event": "schedule_exception.created", "exception_id": item.id})
        return item

    def get(self, exception_id: int) -> ScheduleException:
        item = self._repository.get(exception_id)
        if item is None:
            raise ScheduleExceptionNotFoundError()
        return item

    def list(
        self,
        clinic_id: int | None,
        staff_member_id: int | None,
        exception_type: str | None,
        range_start: datetime | None,
        range_end: datetime | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ScheduleException], int]:
        filters = {"clinic_id": clinic_id, "staff_member_id": staff_member_id, "exception_type": exception_type}
        return self._repository.list(filters, range_start, range_end, (page - 1) * page_size, page_size)

    def update(self, exception_id: int, changes: dict[str, Any]) -> ScheduleException:
        item = self.get(exception_id)
        merged = {field: changes.get(field, getattr(item, field)) for field in EDITABLE_FIELDS}
        ensure_single_target(merged["clinic_id"], merged["staff_member_id"])
        if merged["ends_at"] <= merged["starts_at"]:
            raise InvalidScheduleError("ends_at debe ser posterior a starts_at")
        if "clinic_id" in changes or "staff_member_id" in changes:
            ensure_target_exists(self._session, merged["clinic_id"], merged["staff_member_id"])
        for field in EDITABLE_FIELDS:
            if field in changes:
                setattr(item, field, changes[field])
        self._save(item)
        logger.info("Schedule exception updated", extra={"event": "schedule_exception.updated", "exception_id": item.id})
        return item

    def _save(self, item: ScheduleException) -> None:
        self._repository.add(item)
        self._session.commit()
