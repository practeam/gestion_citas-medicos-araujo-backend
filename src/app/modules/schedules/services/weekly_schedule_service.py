import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.modules.clinics.models.clinic_model import Clinic
from app.modules.clinics.services.clinic_service import ClinicService
from app.modules.schedules.models.clinic_schedule_model import ClinicSchedule
from app.modules.schedules.models.staff_schedule_model import StaffSchedule
from app.modules.schedules.repositories.weekly_schedule_repository import WeeklyScheduleRepository
from app.modules.schedules.schedule_errors import (
    InvalidScheduleError,
    ScheduleNotFoundError,
    ScheduleOverlapError,
)
from app.modules.staff_members.services.staff_member_service import StaffMemberService

logger = logging.getLogger(__name__)

EDITABLE_FIELDS = ("day_of_week", "starts_at", "ends_at", "valid_from", "valid_until")


class WeeklyScheduleService:
    """Reglas comunes de los horarios semanales; el horario inactivo no participa en la disponibilidad."""

    event_prefix = "weekly_schedule"

    def __init__(
        self,
        session: Session,
        model: type,
        owner_field: str,
        ensure_owner: Callable[[int], object],
    ) -> None:
        self._session = session
        self._model = model
        self._owner_field = owner_field
        self._ensure_owner = ensure_owner
        self._repository = WeeklyScheduleRepository(session, model, owner_field)

    def create(self, owner_id: int, data: dict[str, Any]) -> Any:
        self._ensure_owner(owner_id)
        self._check_overlap(owner_id, data, exclude_id=None)
        schedule = self._model(**{self._owner_field: owner_id}, **data)
        self._save(schedule)
        logger.info(
            "Schedule created",
            extra={"event": f"{self.event_prefix}.created", "schedule_id": schedule.id},
        )
        return schedule

    def get(self, owner_id: int, schedule_id: int) -> Any:
        self._ensure_owner(owner_id)
        schedule = self._repository.get(owner_id, schedule_id)
        if schedule is None:
            raise ScheduleNotFoundError()
        return schedule

    def list(
        self, owner_id: int, day_of_week: int | None, is_active: bool | None, page: int, page_size: int
    ) -> tuple[list[Any], int]:
        self._ensure_owner(owner_id)
        return self._repository.list(owner_id, day_of_week, is_active, (page - 1) * page_size, page_size)

    def update(self, owner_id: int, schedule_id: int, changes: dict[str, Any]) -> Any:
        schedule = self.get(owner_id, schedule_id)
        merged = {field: changes.get(field, getattr(schedule, field)) for field in EDITABLE_FIELDS}
        self._validate_ranges(merged)
        if schedule.is_active:
            self._check_overlap(owner_id, merged, exclude_id=schedule.id)
        for field in EDITABLE_FIELDS:
            if field in changes:
                setattr(schedule, field, changes[field])
        self._save(schedule)
        logger.info(
            "Schedule updated",
            extra={"event": f"{self.event_prefix}.updated", "schedule_id": schedule.id},
        )
        return schedule

    def set_status(self, owner_id: int, schedule_id: int, is_active: bool) -> Any:
        schedule = self.get(owner_id, schedule_id)
        if is_active and not schedule.is_active:
            values = {field: getattr(schedule, field) for field in EDITABLE_FIELDS}
            self._check_overlap(owner_id, values, exclude_id=schedule.id)
        schedule.is_active = is_active
        self._save(schedule)
        logger.info(
            "Schedule status changed",
            extra={
                "event": f"{self.event_prefix}.status_changed",
                "schedule_id": schedule.id,
                "is_active": is_active,
            },
        )
        return schedule

    @staticmethod
    def _validate_ranges(values: dict[str, Any]) -> None:
        if values["starts_at"] >= values["ends_at"]:
            raise InvalidScheduleError("starts_at debe ser anterior a ends_at")
        if values["valid_until"] is not None and values["valid_until"] < values["valid_from"]:
            raise InvalidScheduleError("valid_until no puede ser anterior a valid_from")

    def _check_overlap(self, owner_id: int, values: dict[str, Any], exclude_id: int | None) -> None:
        if self._repository.find_overlapping(
            owner_id,
            values["day_of_week"],
            values["starts_at"],
            values["ends_at"],
            values["valid_from"],
            values["valid_until"],
            exclude_id,
        ):
            raise ScheduleOverlapError()

    def _save(self, schedule: Any) -> None:
        self._repository.add(schedule)
        self._session.commit()


class ClinicScheduleService(WeeklyScheduleService):
    event_prefix = "clinic_schedule"

    def __init__(self, session: Session) -> None:
        clinics = ClinicService(session)
        super().__init__(session, ClinicSchedule, "clinic_id", clinics.get)
        self._clinics = clinics

    def get_clinic(self, clinic_id: int) -> Clinic:
        return self._clinics.get(clinic_id)


class StaffScheduleService(WeeklyScheduleService):
    event_prefix = "staff_schedule"

    def __init__(self, session: Session) -> None:
        super().__init__(session, StaffSchedule, "staff_member_id", StaffMemberService(session).get)
