"""Persistencia de los recordatorios y de su cola.

Excepción documentada a «un módulo no importa los modelos de otro» (igual que `dashboard`): solo lee
`appointment`, `appointment_detail`, `procedure`, `patient` y `person` con `JOIN`, para no hacer una
consulta por cita; únicamente escribe en `appointment_reminder`.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.appointments.appointment_constants import STATUS_CONFIRMED
from app.modules.appointments.models.appointment_detail_model import AppointmentDetail
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.patients.models.patient_model import Patient
from app.modules.persons.models.person_model import Person
from app.modules.procedures.models.procedure_model import Procedure
from app.modules.reminders.models.reminder_model import AppointmentReminder
from app.modules.reminders.reminder_constants import STATUS_PROCESSING, STATUS_QUEUED


@dataclass(frozen=True)
class Candidate:
    appointment_id: int
    patient_id: int
    phone_whatsapp: str | None


@dataclass(frozen=True)
class DispatchContext:
    """Estado actual de la cita y del paciente en el momento de enviar."""

    appointment: Appointment
    patient: Patient
    person: Person


class ReminderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # --- búsqueda de citas elegibles ----------------------------------------------------------------

    def find_candidates(self, start: datetime, end: datetime, reminder_type: str) -> list[Candidate]:
        """Citas confirmadas en `[start, end)` de pacientes activos que aceptan recordatorios y aún sin uno.

        Una sola consulta con `JOIN` y exclusión por `NOT EXISTS`; el teléfono se valida después.
        """
        already_reminded = (
            select(AppointmentReminder.id)
            .where(
                AppointmentReminder.appointment_id == Appointment.id,
                AppointmentReminder.reminder_type == reminder_type,
            )
            .exists()
        )
        statement = (
            select(Appointment.id, Appointment.patient_id, Person.phone_whatsapp)
            .join(Patient, Patient.id == Appointment.patient_id)
            .join(Person, Person.id == Patient.person_id)
            .where(
                Appointment.status == STATUS_CONFIRMED,
                Appointment.starts_at >= start,
                Appointment.starts_at < end,
                Patient.is_active.is_(True),
                Patient.allows_reminders.is_(True),
                Person.is_active.is_(True),
                ~already_reminded,
            )
            .order_by(Appointment.starts_at, Appointment.id)
        )
        return [Candidate(*row) for row in self._session.execute(statement)]

    # --- cola -----------------------------------------------------------------------------------------

    def add(self, reminder: AppointmentReminder) -> None:
        self._session.add(reminder)
        self._session.flush()

    def get(self, reminder_id: int) -> AppointmentReminder | None:
        return self._session.get(AppointmentReminder, reminder_id)

    def find_by_external_id(self, external_message_id: str) -> AppointmentReminder | None:
        return self._session.scalars(
            select(AppointmentReminder).where(AppointmentReminder.external_message_id == external_message_id)
        ).first()

    def list_due_ids(self, now: datetime, limit: int) -> list[int]:
        return list(
            self._session.scalars(
                select(AppointmentReminder.id)
                .where(
                    AppointmentReminder.status == STATUS_QUEUED,
                    (AppointmentReminder.next_attempt_at.is_(None)) | (AppointmentReminder.next_attempt_at <= now),
                )
                .order_by(AppointmentReminder.next_attempt_at, AppointmentReminder.id)
                .limit(limit)
            )
        )

    def claim(self, reminder_id: int, now: datetime) -> bool:
        """Toma el trabajo de forma atómica: solo una sesión puede pasarlo de `queued` a `processing`."""
        result = self._session.execute(
            update(AppointmentReminder)
            .where(AppointmentReminder.id == reminder_id, AppointmentReminder.status == STATUS_QUEUED)
            .values(
                status=STATUS_PROCESSING,
                locked_at=now,
                attempt_count=AppointmentReminder.attempt_count + 1,
                updated_at=now,
            )
        )
        return result.rowcount == 1

    def list_stale_ids(self, locked_before: datetime) -> list[int]:
        return list(
            self._session.scalars(
                select(AppointmentReminder.id).where(
                    AppointmentReminder.status == STATUS_PROCESSING,
                    AppointmentReminder.locked_at < locked_before,
                )
            )
        )

    # --- contexto del envío -----------------------------------------------------------------------------

    def get_context(self, appointment_id: int, patient_id: int) -> DispatchContext | None:
        row = self._session.execute(
            select(Appointment, Patient, Person)
            .join(Patient, Patient.id == Appointment.patient_id)
            .join(Person, Person.id == Patient.person_id)
            .where(Appointment.id == appointment_id, Patient.id == patient_id)
        ).first()
        return DispatchContext(*row) if row else None

    def procedure_names(self, appointment_id: int) -> list[str]:
        return list(
            self._session.scalars(
                select(Procedure.name)
                .join(AppointmentDetail, AppointmentDetail.procedure_id == Procedure.id)
                .where(AppointmentDetail.appointment_id == appointment_id)
                .order_by(AppointmentDetail.id)
            )
        )
