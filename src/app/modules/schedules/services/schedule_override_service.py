import logging
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.modules.schedules.models.schedule_override_model import ScheduleOverride
from app.modules.schedules.repositories.interval_repository import IntervalRepository
from app.modules.schedules.schedule_errors import (
    InvalidScheduleError,
    ScheduleOverrideNotFoundError,
    ScheduleOverrideOverlapError,
)
from app.modules.schedules.services.schedule_target import ensure_target_exists

logger = logging.getLogger(__name__)


class ScheduleOverrideService:
    """Intervalos puntuales que agregan disponibilidad. Se rechazan los activos solapados del mismo objetivo."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = IntervalRepository(session, ScheduleOverride)

    def create(self, data: dict[str, Any]) -> ScheduleOverride:
        ensure_target_exists(self._session, data["clinic_id"], data["staff_member_id"])
        if data["is_active"]:
            self._check_overlap(data["clinic_id"], data["staff_member_id"], data["starts_at"], data["ends_at"], None)
        item = ScheduleOverride(**data)
        self._save(item)
        logger.info("Schedule override created", extra={"event": "schedule_override.created", "override_id": item.id})
        return item

    def get(self, override_id: int) -> ScheduleOverride:
        item = self._repository.get(override_id)
        if item is None:
            raise ScheduleOverrideNotFoundError()
        return item

    def list(
        self,
        clinic_id: int | None,
        staff_member_id: int | None,
        is_active: bool | None,
        range_start: datetime | None,
        range_end: datetime | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ScheduleOverride], int]:
        filters = {"clinic_id": clinic_id, "staff_member_id": staff_member_id, "is_active": is_active}
        return self._repository.list(filters, range_start, range_end, (page - 1) * page_size, page_size)

    def update(self, override_id: int, changes: dict[str, Any]) -> ScheduleOverride:
        item = self.get(override_id)
        starts_at = changes.get("starts_at", item.starts_at)
        ends_at = changes.get("ends_at", item.ends_at)
        if ends_at <= starts_at:
            raise InvalidScheduleError("ends_at debe ser posterior a starts_at")
        if item.is_active:
            self._check_overlap(item.clinic_id, item.staff_member_id, starts_at, ends_at, item.id)
        for field in ("starts_at", "ends_at", "reason"):
            if field in changes:
                setattr(item, field, changes[field])
        self._save(item)
        logger.info("Schedule override updated", extra={"event": "schedule_override.updated", "override_id": item.id})
        return item

    def set_status(self, override_id: int, is_active: bool) -> ScheduleOverride:
        item = self.get(override_id)
        if is_active and not item.is_active:
            self._check_overlap(item.clinic_id, item.staff_member_id, item.starts_at, item.ends_at, item.id)
        item.is_active = is_active
        self._save(item)
        logger.info(
            "Schedule override status changed",
            extra={"event": "schedule_override.status_changed", "override_id": item.id, "is_active": is_active},
        )
        return item

    def _check_overlap(self, clinic_id, staff_member_id, starts_at, ends_at, exclude_id) -> None:
        if self._repository.find_overlapping_active(clinic_id, staff_member_id, starts_at, ends_at, exclude_id):
            raise ScheduleOverrideOverlapError()

    def _save(self, item: ScheduleOverride) -> None:
        self._repository.add(item)
        self._session.commit()
