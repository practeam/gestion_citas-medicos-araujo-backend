import logging
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.modules.appointments.appointment_constants import (
    ALLOWED_TRANSITIONS,
    BLOCKING_STATUSES,
    STATUS_PENDING,
)
from app.modules.appointments.appointment_exceptions import (
    AppointmentDetailsExceedDurationError,
    AppointmentInvalidIntervalError,
    AppointmentInvalidTransitionError,
    AppointmentNotEditableError,
    AppointmentNotFoundError,
    AppointmentOutsideAvailabilityError,
    AppointmentOverlapError,
    AppointmentPatientNotAllowedError,
    AppointmentPatientNotFoundError,
    AppointmentStaffNotFoundError,
)
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.appointments.repositories.appointment_repository import AppointmentRepository
from app.modules.availability.availability_service import AvailabilityService
from app.modules.patients.patient_exceptions import PatientNotFoundError
from app.modules.patients.services.patient_service import PatientService
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.staff_member_exceptions import StaffMemberNotFoundError
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class AppointmentService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = AppointmentRepository(session)
        self._patients = PatientService(session)
        self._staff = StaffMemberService(session)
        self._availability = AvailabilityService(session)

    # --- consultas ----------------------------------------------------------------------------

    def get(self, appointment_id: int) -> Appointment:
        appointment = self._repository.get(appointment_id)
        if appointment is None:
            raise AppointmentNotFoundError()
        return appointment

    def list(
        self,
        patient_id: int | None,
        staff_member_id: int | None,
        status: str | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Appointment], int]:
        return self._repository.list(
            patient_id, staff_member_id, status, starts_from, starts_to, sort_by, order,
            (page - 1) * page_size, page_size,
        )  # fmt: skip

    def list_for_patient(self, patient_id: int, **filters: Any) -> tuple[list[Appointment], int]:
        self._patients.get(patient_id)  # 404 si el paciente no existe
        return self.list(patient_id=patient_id, staff_member_id=None, **filters)

    def list_for_staff_member(self, staff_member_id: int, **filters: Any) -> tuple[list[Appointment], int]:
        self._staff.get(staff_member_id)  # 404 si el personal no existe
        return self.list(patient_id=None, staff_member_id=staff_member_id, **filters)

    # --- escritura ----------------------------------------------------------------------------

    def create(
        self, patient_id: int, staff_member_id: int, starts_at: datetime, ends_at: datetime, reason: str | None
    ) -> Appointment:
        self._ensure_patient_allowed(patient_id)
        self._ensure_staff_allowed(staff_member_id)
        self._ensure_slot_is_free(staff_member_id, starts_at, ends_at, exclude_id=None)

        appointment = Appointment(
            patient_id=patient_id,
            staff_member_id=staff_member_id,
            starts_at=starts_at,
            ends_at=ends_at,
            status=STATUS_PENDING,
            reason=reason,
        )
        self._repository.add(appointment)
        self._session.commit()
        logger.info(
            "Appointment created",
            extra={"event": "appointment.created", "appointment_id": appointment.id},
        )
        return appointment

    def update(self, appointment_id: int, changes: dict[str, Any]) -> Appointment:
        """Reprograma o edita: recalcula la disponibilidad excluyendo la cita actual, de forma atómica."""
        appointment = self.get(appointment_id)
        if appointment.status not in BLOCKING_STATUSES:
            raise AppointmentNotEditableError()

        staff_member_id = changes.get("staff_member_id", appointment.staff_member_id)
        starts_at = changes.get("starts_at", appointment.starts_at)
        ends_at = changes.get("ends_at", appointment.ends_at)
        if ends_at <= starts_at:
            raise AppointmentInvalidIntervalError()

        schedule_changed = (
            staff_member_id != appointment.staff_member_id
            or starts_at != appointment.starts_at
            or ends_at != appointment.ends_at
        )
        if schedule_changed:
            if staff_member_id != appointment.staff_member_id:
                self._ensure_staff_allowed(staff_member_id)
            else:
                self._repository.lock_staff_member(staff_member_id)
            self._ensure_slot_is_free(staff_member_id, starts_at, ends_at, exclude_id=appointment.id, locked=True)
            self._ensure_details_fit(appointment.id, starts_at, ends_at)

        appointment.staff_member_id = staff_member_id
        appointment.starts_at = starts_at
        appointment.ends_at = ends_at
        if "reason" in changes:
            appointment.reason = changes["reason"]
        self._repository.add(appointment)
        self._session.commit()
        logger.info(
            "Appointment updated",
            extra={"event": "appointment.updated", "appointment_id": appointment.id},
        )
        return appointment

    def set_status(self, appointment_id: int, status: str) -> Appointment:
        appointment = self.get(appointment_id)
        if status not in ALLOWED_TRANSITIONS[appointment.status]:
            raise AppointmentInvalidTransitionError(
                f"No se permite pasar de '{appointment.status}' a '{status}'"
            )
        appointment.status = status
        self._repository.add(appointment)
        self._session.commit()
        logger.info(
            "Appointment status changed",
            extra={"event": "appointment.status_changed", "appointment_id": appointment.id, "status": status},
        )
        return appointment

    # --- reglas -------------------------------------------------------------------------------

    def _ensure_patient_allowed(self, patient_id: int) -> None:
        try:
            patient, person = self._patients.get(patient_id)
        except PatientNotFoundError as exc:
            raise AppointmentPatientNotFoundError() from exc
        if not (patient.is_active and person.is_active):
            raise AppointmentPatientNotAllowedError()

    def _ensure_staff_allowed(self, staff_member_id: int) -> None:
        """Existe y puede recibir trabajo; además toma el bloqueo de reservas de ese trabajador."""
        try:
            self._staff.ensure_can_receive_work(staff_member_id)
        except StaffMemberNotFoundError as exc:
            raise AppointmentStaffNotFoundError() from exc
        self._repository.lock_staff_member(staff_member_id)

    def _ensure_slot_is_free(
        self,
        staff_member_id: int,
        starts_at: datetime,
        ends_at: datetime,
        exclude_id: int | None,
        locked: bool = False,
    ) -> None:
        if not locked:
            self._repository.lock_staff_member(staff_member_id)
        if not self._availability.is_within_staff_schedule(staff_member_id, starts_at, ends_at):
            raise AppointmentOutsideAvailabilityError()
        if self._availability.has_conflicting_appointment(staff_member_id, starts_at, ends_at, exclude_id):
            raise AppointmentOverlapError()

    def _ensure_details_fit(self, appointment_id: int, starts_at: datetime, ends_at: datetime) -> None:
        reserved_minutes = (ends_at - starts_at).total_seconds() / 60
        if self._repository.sum_detail_minutes(appointment_id) > reserved_minutes:
            raise AppointmentDetailsExceedDurationError()
