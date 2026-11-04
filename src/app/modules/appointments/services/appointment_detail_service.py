import logging
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.modules.appointments.appointment_constants import BLOCKING_STATUSES
from app.modules.appointments.appointment_detail_exceptions import (
    AppointmentDetailNotFoundError,
    AppointmentDetailsLockedError,
    DetailPriceNotAllowedError,
    DetailProcedureInactiveError,
    DetailProcedureNotFoundError,
)
from app.modules.appointments.appointment_exceptions import AppointmentDetailsExceedDurationError
from app.modules.appointments.models.appointment_detail_model import AppointmentDetail
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.appointments.repositories.appointment_detail_repository import (
    AppointmentDetailRepository,
)
from app.modules.appointments.services.appointment_service import AppointmentService
from app.modules.procedures.procedure_exceptions import ProcedureNotFoundError
from app.modules.procedures.services.procedure_service import ProcedureService

logger = logging.getLogger(__name__)


class AppointmentDetailService:
    """Líneas de procedimientos con precio y duración como *snapshot* del momento de agregarlas.

    `duration_minutes` es la duración **total** de la línea (`base_duration_minutes * quantity`);
    `unit_price` es el precio por unidad. El intervalo de la cita no se mueve automáticamente: se
    exige que la duración reservada sea al menos la suma de las duraciones de los detalles.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = AppointmentDetailRepository(session)
        self._appointments = AppointmentService(session)
        self._procedures = ProcedureService(session)

    def list(self, appointment_id: int) -> list[AppointmentDetail]:
        self._appointments.get(appointment_id)
        return self._repository.list(appointment_id)

    def get(self, appointment_id: int, detail_id: int) -> AppointmentDetail:
        self._appointments.get(appointment_id)
        detail = self._repository.get(appointment_id, detail_id)
        if detail is None:
            raise AppointmentDetailNotFoundError()
        return detail

    def create(
        self, appointment_id: int, procedure_id: int, quantity: int, unit_price: Decimal | None, notes: str | None
    ) -> AppointmentDetail:
        appointment = self._editable_appointment(appointment_id)
        try:
            procedure = self._procedures.get(procedure_id)
        except ProcedureNotFoundError as exc:
            raise DetailProcedureNotFoundError() from exc
        if not procedure.is_active:
            raise DetailProcedureInactiveError()
        if unit_price is not None and unit_price != procedure.base_price:
            raise DetailPriceNotAllowedError()

        duration = procedure.base_duration_minutes * quantity
        self._ensure_fits(appointment, self._repository.sum_minutes(appointment_id) + duration)
        detail = AppointmentDetail(
            appointment_id=appointment_id,
            procedure_id=procedure_id,
            quantity=quantity,
            unit_price=procedure.base_price,
            duration_minutes=duration,
            notes=notes,
        )
        self._repository.add(detail)
        self._session.commit()
        logger.info(
            "Appointment detail created",
            extra={"event": "appointment_detail.created", "appointment_id": appointment_id, "detail_id": detail.id},
        )
        return detail

    def update(self, appointment_id: int, detail_id: int, changes: dict[str, Any]) -> AppointmentDetail:
        appointment = self._editable_appointment(appointment_id)
        detail = self.get(appointment_id, detail_id)
        if "quantity" in changes and changes["quantity"] != detail.quantity:
            # La duración por unidad sale del snapshot guardado, no del catálogo actual.
            per_unit = detail.duration_minutes // detail.quantity
            new_duration = per_unit * changes["quantity"]
            others = self._repository.sum_minutes(appointment_id, exclude_id=detail.id)
            self._ensure_fits(appointment, others + new_duration)
            detail.quantity = changes["quantity"]
            detail.duration_minutes = new_duration
        if "notes" in changes:
            detail.notes = changes["notes"]
        self._repository.add(detail)
        self._session.commit()
        logger.info(
            "Appointment detail updated",
            extra={"event": "appointment_detail.updated", "appointment_id": appointment_id, "detail_id": detail.id},
        )
        return detail

    def remove(self, appointment_id: int, detail_id: int) -> AppointmentDetail:
        self._editable_appointment(appointment_id)
        detail = self.get(appointment_id, detail_id)
        self._repository.delete(detail)
        self._session.commit()
        logger.info(
            "Appointment detail removed",
            extra={"event": "appointment_detail.removed", "appointment_id": appointment_id, "detail_id": detail_id},
        )
        return detail

    def _editable_appointment(self, appointment_id: int) -> Appointment:
        # Bloquea la fila de la cita antes de sumar o modificar sus detalles (evita carreras).
        appointment = self._appointments.get_locked(appointment_id)
        if appointment.status not in BLOCKING_STATUSES:  # completada o cancelada: se conserva el historial
            raise AppointmentDetailsLockedError()
        return appointment

    @staticmethod
    def _ensure_fits(appointment: Appointment, total_minutes: int) -> None:
        reserved = (appointment.ends_at - appointment.starts_at).total_seconds() / 60
        if total_minutes > reserved:
            raise AppointmentDetailsExceedDurationError()
