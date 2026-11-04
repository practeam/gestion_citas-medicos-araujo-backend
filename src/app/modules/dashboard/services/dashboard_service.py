import logging
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.appointments.appointment_constants import (
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_CONFIRMED,
    STATUS_PENDING,
)
from app.modules.clinics.services.clinic_service import ClinicService
from app.modules.dashboard.dashboard_period import (
    Granularity,
    bucket_starts,
    choose_granularity,
    ensure_series_size,
    resolve_range,
    utc_bounds,
)
from app.modules.dashboard.repositories.dashboard_repository import DashboardRepository
from app.modules.dashboard.schemas.dashboard_request import DashboardFilters
from app.modules.dashboard.schemas.dashboard_response import (
    DashboardCards,
    DashboardPeriod,
    DashboardResult,
    StatusSlice,
    TimeSeriesPoint,
)

logger = logging.getLogger(__name__)

STATUS_LABELS = (
    (STATUS_PENDING, "Pendiente"),
    (STATUS_CONFIRMED, "Confirmada"),
    (STATUS_COMPLETED, "Completada"),
    (STATUS_CANCELLED, "Cancelada"),
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DashboardService:
    """Indicadores y gráficas de pacientes y citas para un periodo, en la zona horaria de la clínica."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = DashboardRepository(session)
        self._clinics = ClinicService(session)

    def get_dashboard(self, filters: DashboardFilters) -> DashboardResult:
        time_zone = self._clinic_time_zone()
        tz = ZoneInfo(time_zone)
        today = _utc_now().astimezone(tz).date()

        start, end = resolve_range(filters.period, today, filters.start_date, filters.end_date)
        granularity = filters.group_by or choose_granularity(start, end)
        ensure_series_size(start, end, granularity)
        ensure_series_size(start, end, "month")
        lower, upper = utc_bounds(tz, start, end)

        total_patients, new_patients = self._repository.patient_counts(lower, upper)
        status_counts = self._repository.appointment_status_counts(lower, upper)
        total_appointments = sum(status_counts.values())
        today_lower, today_upper = utc_bounds(tz, today, today)

        cards = DashboardCards(
            total_patients=total_patients,
            new_patients=new_patients,
            total_appointments=total_appointments,
            appointments_today=self._repository.appointment_count(today_lower, today_upper),
        )

        appointments_by = {
            g: self._repository.appointment_series(time_zone, g, lower, upper) for g in {granularity, "month"}
        }
        patients_by = {g: self._repository.patient_series(time_zone, g, lower, upper) for g in {granularity, "month"}}

        return DashboardResult(
            period=DashboardPeriod(
                period=filters.period, start_date=start, end_date=end,
                time_zone=time_zone, today=today, granularity=granularity,
            ),  # fmt: skip
            cards=cards,
            appointments_evolution=self._series(start, end, granularity, appointments_by[granularity]),
            patients_evolution=self._series(start, end, granularity, patients_by[granularity]),
            appointments_by_status=self._status_slices(status_counts, total_appointments),
            patients_by_month=self._series(start, end, "month", patients_by["month"]),
            appointments_by_month=self._series(start, end, "month", appointments_by["month"]),
        )

    # --- internos ------------------------------------------------------------------------------

    def _clinic_time_zone(self) -> str:
        """Zona horaria de la primera clínica activa (`clinic` no se relaciona con citas ni pacientes)."""
        clinics, _ = self._clinics.list(None, True, "id", "asc", 1, 1)
        name = clinics[0].time_zone if clinics else get_settings().app_timezone
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            logger.warning("Invalid clinic time zone", extra={"event": "dashboard.invalid_time_zone"})
            name = get_settings().app_timezone
        return name

    @staticmethod
    def _series(start: date, end: date, granularity: Granularity, counts: dict[date, int]) -> list[TimeSeriesPoint]:
        """Serie continua: los intervalos sin datos se representan con cero."""
        return [TimeSeriesPoint(period_start=d, count=counts.get(d, 0)) for d in bucket_starts(start, end, granularity)]

    @staticmethod
    def _status_slices(counts: dict[str, int], total: int) -> list[StatusSlice]:
        return [
            StatusSlice(
                status=status, label=label, count=counts.get(status, 0),
                percentage=round(counts.get(status, 0) * 100 / total, 2) if total else 0.0,
            )  # fmt: skip
            for status, label in STATUS_LABELS
        ]
