from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.appointments.models.appointment_model import Appointment
from app.modules.dashboard.repositories.sql_functions import local_bucket
from app.modules.patients.models.patient_model import Patient


class DashboardRepository:
    """Agregaciones de solo lectura sobre `patient` y `appointment`; el cálculo se hace en la base de datos.

    Todos los rangos son semiabiertos `[inicio, fin)` en UTC y usan una sola tabla (sin JOIN, por lo
    que no hay duplicados) para aprovechar `ix_patient_registered_at` e `ix_appointment_starts_at_status`.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def patient_counts(self, start: datetime, end: datetime) -> tuple[int, int]:
        """(pacientes registrados hasta `end`, nuevos pacientes entre `start` y `end`) en una consulta."""
        statement = select(func.count(), func.count().filter(Patient.registered_at >= start)).where(
            Patient.registered_at < end
        )
        total, new = self._session.execute(statement).one()
        return int(total), int(new)

    def appointment_status_counts(self, start: datetime, end: datetime) -> dict[str, int]:
        statement = (
            select(Appointment.status, func.count())
            .where(Appointment.starts_at >= start, Appointment.starts_at < end)
            .group_by(Appointment.status)
        )
        return {status: int(count) for status, count in self._session.execute(statement).all()}

    def appointment_count(self, start: datetime, end: datetime) -> int:
        statement = select(func.count()).where(Appointment.starts_at >= start, Appointment.starts_at < end)
        return int(self._session.scalar(statement) or 0)

    def appointment_series(
        self, time_zone: str, granularity: str, start: datetime, end: datetime
    ) -> dict[date, int]:
        bucket = local_bucket(Appointment.starts_at, time_zone, granularity)
        statement = (
            select(bucket, func.count())
            .where(Appointment.starts_at >= start, Appointment.starts_at < end)
            .group_by(bucket)
        )
        return {day: int(count) for day, count in self._session.execute(statement).all()}

    def patient_series(
        self, time_zone: str, granularity: str, start: datetime, end: datetime
    ) -> dict[date, int]:
        bucket = local_bucket(Patient.registered_at, time_zone, granularity)
        statement = (
            select(bucket, func.count())
            .where(Patient.registered_at >= start, Patient.registered_at < end)
            .group_by(bucket)
        )
        return {day: int(count) for day, count in self._session.execute(statement).all()}
