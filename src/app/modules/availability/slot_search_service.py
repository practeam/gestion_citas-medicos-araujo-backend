"""Búsqueda de huecos libres para citas (spec 30 §7).

Aditivo: no reescribe la disponibilidad. Reutiliza `AvailabilityService.effective_staff_intervals` (horario de la
clínica ∩ horario del personal − excepciones) y descuenta las citas que bloquean agenda. La creación de la cita
sigue validándose en `AppointmentService.create`, que es la única que decide si un hueco es reservable.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.appointments.appointment_constants import BLOCKING_STATUSES
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.availability.availability_service import AvailabilityService, Interval, subtract_intervals

UTC = timezone.utc


@dataclass(frozen=True)
class Slot:
    staff_member_id: int
    starts_at: datetime
    ends_at: datetime


class SlotSearchService:
    def __init__(self, session: Session, timezone_name: str | None = None) -> None:
        self._session = session
        self._timezone = ZoneInfo(timezone_name or get_settings().app_timezone)
        self._availability = AvailabilityService(session, timezone_name)

    def find_free_slots(
        self,
        staff_member_ids: list[int],
        window_start: datetime,
        window_end: datetime,
        duration_minutes: int,
        step_minutes: int,
        exclude_appointment_id: int | None = None,
    ) -> list[Slot]:
        """Inicios posibles cada `step_minutes` (alineados a la hora local) cuya duración completa cabe en un hueco libre."""
        window_start, window_end = window_start.astimezone(UTC), window_end.astimezone(UTC)
        duration = timedelta(minutes=duration_minutes)
        slots: list[Slot] = []
        for staff_id in staff_member_ids:
            free = subtract_intervals(
                self._availability.effective_staff_intervals(staff_id, window_start, window_end),
                self._busy_intervals(staff_id, window_start, window_end, exclude_appointment_id),
            )
            for interval in free:
                start = self._align_up(max(interval.start, window_start), step_minutes)
                while start + duration <= min(interval.end, window_end):
                    slots.append(Slot(staff_id, start, start + duration))
                    start += timedelta(minutes=step_minutes)
        return sorted(slots, key=lambda slot: (slot.starts_at, slot.staff_member_id))

    def appointments_on_day(
        self, staff_member_id: int, day_start: datetime, day_end: datetime, exclude_appointment_id: int | None = None
    ) -> int:
        """Citas que bloquean agenda ese día (sirve para repartir entre profesionales)."""
        return len(self._busy_intervals(staff_member_id, day_start, day_end, exclude_appointment_id))

    # ------------------------------------------------------------------------------------------

    def _busy_intervals(
        self, staff_member_id: int, start: datetime, end: datetime, exclude_appointment_id: int | None = None
    ) -> list[Interval]:
        statement = select(Appointment.starts_at, Appointment.ends_at).where(
            Appointment.staff_member_id == staff_member_id,
            Appointment.status.in_(BLOCKING_STATUSES),
            Appointment.starts_at < end,
            Appointment.ends_at > start,
        )
        if exclude_appointment_id is not None:  # al reprogramar, la propia cita no ocupa su hueco
            statement = statement.where(Appointment.id != exclude_appointment_id)
        rows = self._session.execute(statement).all()
        return [Interval(row[0], row[1]) for row in rows]

    def _align_up(self, moment: datetime, step_minutes: int) -> datetime:
        """Primer instante >= `moment` cuyos minutos locales (desde medianoche) son múltiplo de `step_minutes`."""
        local = moment.astimezone(self._timezone)
        minutes = local.hour * 60 + local.minute + (1 if local.second or local.microsecond else 0)
        rounded = -(-minutes // step_minutes) * step_minutes
        aligned = local.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=rounded)
        return aligned.astimezone(UTC)
