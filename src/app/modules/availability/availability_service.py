from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.appointments.appointment_constants import BLOCKING_STATUSES
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.clinics.models.clinic_model import Clinic
from app.modules.clinics.services.clinic_service import ClinicService
from app.modules.schedules.models.clinic_schedule_model import ClinicSchedule
from app.modules.schedules.models.schedule_exception_model import ScheduleException
from app.modules.schedules.models.schedule_override_model import ScheduleOverride
from app.modules.schedules.models.staff_schedule_model import StaffSchedule

UTC = timezone.utc


@dataclass(frozen=True, order=True)
class Interval:
    """Intervalo semiabierto [start, end) en UTC."""

    start: datetime
    end: datetime


def merge_intervals(intervals: list[Interval]) -> list[Interval]:
    merged: list[Interval] = []
    for item in sorted(intervals):
        if merged and item.start <= merged[-1].end:
            if item.end > merged[-1].end:
                merged[-1] = Interval(merged[-1].start, item.end)
        else:
            merged.append(item)
    return merged


def subtract_intervals(intervals: list[Interval], blocks: list[Interval]) -> list[Interval]:
    """Resta los bloqueos, incluidos los que solapan solo en parte; nunca agrega tiempo."""
    result = list(intervals)
    for block in merge_intervals(blocks):
        remaining: list[Interval] = []
        for item in result:
            if block.end <= item.start or block.start >= item.end:
                remaining.append(item)
                continue
            if item.start < block.start:
                remaining.append(Interval(item.start, block.start))
            if block.end < item.end:
                remaining.append(Interval(block.end, item.end))
        result = remaining
    return result


def clip_intervals(intervals: list[Interval], start: datetime, end: datetime) -> list[Interval]:
    clipped = [Interval(max(i.start, start), min(i.end, end)) for i in intervals]
    return [i for i in clipped if i.start < i.end]


def intersect_intervals(first: list[Interval], second: list[Interval]) -> list[Interval]:
    """Intersección de dos listas de intervalos; el resultado nunca excede a ninguna de las dos."""
    result: list[Interval] = []
    for a in merge_intervals(first):
        for b in merge_intervals(second):
            start, end = max(a.start, b.start), min(a.end, b.end)
            if start < end:
                result.append(Interval(start, end))
    return merge_intervals(result)


def interval_fits(intervals: list[Interval], start: datetime, end: datetime) -> bool:
    """La duración completa debe caber dentro de un único intervalo disponible."""
    return any(i.start <= start and end <= i.end for i in intervals)


class AvailabilityService:
    """Único lugar donde se calcula la disponibilidad (no se duplica en los endpoints de horarios).

    Precedencia (spec 16): horarios semanales activos y vigentes → + modificaciones activas →
    − excepciones (tienen prioridad sobre las modificaciones) → − citas que bloquean agenda.

    Para las citas (spec 22, que sustituye al ADR-006) la disponibilidad efectiva del personal es
    `apertura de la clínica ∩ (horario semanal del personal ∪ overrides del personal) − excepciones
    del personal`. La apertura de la clínica ya incluye sus overrides (aperturas extraordinarias) y
    descuenta sus excepciones; por sí sola no habilita a nadie y un override individual nunca la amplía.
    Como `clinic` no se relaciona con `staff_member`, se usa la unión de las clínicas activas.
    """

    def __init__(self, session: Session, timezone_name: str | None = None) -> None:
        self._session = session
        self._timezone = ZoneInfo(timezone_name or get_settings().app_timezone)

    # --- intervalos disponibles ---------------------------------------------------------------

    def staff_intervals(
        self, staff_member_id: int, window_start: datetime, window_end: datetime
    ) -> list[Interval]:
        return self._effective(
            StaffSchedule, "staff_member_id", staff_member_id, self._timezone, window_start, window_end
        )

    def clinic_intervals(
        self, clinic_id: int, window_start: datetime, window_end: datetime
    ) -> list[Interval]:
        """Apertura de la clínica, interpretada con `clinic.time_zone`."""
        clinic = ClinicService(self._session).get(clinic_id)
        return self._effective(
            ClinicSchedule, "clinic_id", clinic_id, ZoneInfo(clinic.time_zone), window_start, window_end
        )

    def open_clinic_intervals(self, window_start: datetime, window_end: datetime) -> list[Interval]:
        """Apertura efectiva (horario + overrides − excepciones) de las clínicas activas."""
        clinic_ids = self._session.scalars(select(Clinic.id).where(Clinic.is_active.is_(True))).all()
        intervals: list[Interval] = []
        for clinic_id in clinic_ids:
            intervals += self.clinic_intervals(clinic_id, window_start, window_end)
        return merge_intervals(intervals)

    def effective_staff_intervals(
        self, staff_member_id: int, window_start: datetime, window_end: datetime
    ) -> list[Interval]:
        """Intervalos en los que el personal puede recibir citas (ver la docstring de la clase)."""
        clinic_open = self.open_clinic_intervals(window_start, window_end)
        if not clinic_open:
            return []
        weekly = self._weekly_intervals(
            StaffSchedule, "staff_member_id", staff_member_id, self._timezone,
            window_start.astimezone(self._timezone).date(), window_end.astimezone(self._timezone).date(),
        )  # fmt: skip
        utc_start, utc_end = window_start.astimezone(UTC), window_end.astimezone(UTC)
        overrides = self._intervals(
            ScheduleOverride, "staff_member_id", staff_member_id, utc_start, utc_end, only_active=True
        )
        exceptions = self._intervals(ScheduleException, "staff_member_id", staff_member_id, utc_start, utc_end)
        own = subtract_intervals(merge_intervals(weekly + overrides), exceptions)
        return clip_intervals(intersect_intervals(own, clinic_open), utc_start, utc_end)

    # --- comprobaciones para citas ------------------------------------------------------------

    def is_within_staff_schedule(self, staff_member_id: int, start: datetime, end: datetime) -> bool:
        """Todo el intervalo está cubierto de forma continua por la disponibilidad efectiva."""
        return interval_fits(self.effective_staff_intervals(staff_member_id, start, end), start, end)

    def has_conflicting_appointment(
        self, staff_member_id: int, start: datetime, end: datetime, exclude_id: int | None = None
    ) -> bool:
        statement = select(Appointment.id).where(
            Appointment.staff_member_id == staff_member_id,
            Appointment.status.in_(BLOCKING_STATUSES),
            Appointment.starts_at < end,
            Appointment.ends_at > start,
        )
        if exclude_id is not None:
            statement = statement.where(Appointment.id != exclude_id)
        return self._session.scalars(statement.limit(1)).first() is not None

    # --- algoritmo común ----------------------------------------------------------------------

    def _effective(
        self,
        weekly_model: type,
        owner_field: str,
        owner_id: int,
        tz: ZoneInfo,
        window_start: datetime,
        window_end: datetime,
    ) -> list[Interval]:
        window_start, window_end = window_start.astimezone(UTC), window_end.astimezone(UTC)
        first_day = window_start.astimezone(tz).date()
        last_day = window_end.astimezone(tz).date()

        weekly = self._weekly_intervals(weekly_model, owner_field, owner_id, tz, first_day, last_day)
        overrides = self._intervals(ScheduleOverride, owner_field, owner_id, window_start, window_end, only_active=True)
        exceptions = self._intervals(ScheduleException, owner_field, owner_id, window_start, window_end)

        available = subtract_intervals(merge_intervals(weekly + overrides), exceptions)
        return clip_intervals(available, window_start, window_end)

    def _weekly_intervals(
        self, model: type, owner_field: str, owner_id: int, tz: ZoneInfo, first_day: date, last_day: date
    ) -> list[Interval]:
        rows = self._session.scalars(
            select(model).where(
                getattr(model, owner_field) == owner_id,
                model.is_active.is_(True),
                model.valid_from <= last_day,
            )
        ).all()
        intervals: list[Interval] = []
        day = first_day - timedelta(days=0)
        while day <= last_day:
            for row in rows:
                if (
                    row.day_of_week == day.isoweekday()
                    and row.valid_from <= day
                    and (row.valid_until is None or row.valid_until >= day)
                ):
                    start = datetime.combine(day, row.starts_at, tzinfo=tz).astimezone(UTC)
                    end = datetime.combine(day, row.ends_at, tzinfo=tz).astimezone(UTC)
                    intervals.append(Interval(start, end))
            day += timedelta(days=1)
        return intervals

    def _intervals(
        self,
        model: type,
        owner_field: str,
        owner_id: int,
        window_start: datetime,
        window_end: datetime,
        only_active: bool = False,
    ) -> list[Interval]:
        statement = select(model).where(
            getattr(model, owner_field) == owner_id,
            model.starts_at < window_end,
            model.ends_at > window_start,
        )
        if only_active:
            statement = statement.where(model.is_active.is_(True))
        return [Interval(row.starts_at, row.ends_at) for row in self._session.scalars(statement).all()]
