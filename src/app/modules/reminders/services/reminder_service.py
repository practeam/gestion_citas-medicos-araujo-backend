"""Recordatorios de citas: elegibilidad, cola persistente y envío mediante un proveedor de notificaciones.

El servicio decide qué se envía y a quién; el proveedor (`NotificationProvider`) decide cómo se entrega.
No conoce WhatsApp. Cada transición de estado se confirma en su propia transacción, de modo que el error de
un envío nunca afecta a los demás y un trabajo nunca queda a medias sin rastro en la base de datos.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.appointments.appointment_constants import STATUS_CONFIRMED
from app.modules.conversations.services.conversation_service import phone_digits
from app.modules.reminders.models.reminder_model import AppointmentReminder
from app.modules.reminders.providers.notification_provider import (
    NotificationError,
    NotificationProvider,
    ReminderNotification,
)
from app.modules.reminders.reminder_constants import (
    BATCH_SIZE,
    CHANNEL_WHATSAPP,
    MAX_ATTEMPTS,
    MAX_REASON_LENGTH,
    NEUTRAL_REASON,
    REMINDER_TYPE_WHATSAPP_24H,
    REPLY_CONTEXT,
    RETRY_BASE_SECONDS,
    STALE_PROCESSING,
    STATUS_DELIVERED,
    STATUS_FAILED,
    STATUS_PROCESSING,
    STATUS_QUEUED,
    STATUS_SENT,
    STATUS_SKIPPED,
    STATUS_UNCERTAIN,
    WINDOW,
)
from app.modules.reminders.repositories.reminder_repository import DispatchContext, ReminderRepository

logger = logging.getLogger(__name__)

DELIVERY_CONFIRMED = {"delivered", "read", "played"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class EnqueueResult:
    window_start: datetime
    window_end: datetime
    candidates: int
    queued: int
    invalid_phone: int
    duplicates: int


@dataclass(frozen=True)
class ProcessResult:
    claimed: int = 0
    sent: int = 0
    skipped: int = 0
    retried: int = 0
    failed: int = 0
    uncertain: int = 0
    errors: int = 0


def _clean(text: str) -> str:
    """Una sola línea sin saltos ni espacios repetidos (las plantillas de WhatsApp no admiten otra cosa)."""
    return " ".join(text.split())


class ReminderService:
    def __init__(
        self,
        session: Session,
        provider: NotificationProvider | None = None,
        time_zone: str = "America/Lima",
    ) -> None:
        self._session = session
        self._repository = ReminderRepository(session)
        self._provider = provider
        self._time_zone = ZoneInfo(time_zone)

    # ------------------------------------------------------------------------------------------
    # Proceso programado: busca citas elegibles y las encola. No envía nada.
    # ------------------------------------------------------------------------------------------

    def enqueue_due(self, now: datetime | None = None) -> EnqueueResult:
        """Registra y encola un recordatorio por cada cita elegible de `[now, now + 24 h)`.

        Idempotente: la restricción única `(cita, tipo)` evita duplicados aunque el proceso se ejecute
        dos veces o dos instancias coincidan.
        """
        now = now or utcnow()
        end = now + WINDOW
        candidates = self._repository.find_candidates(now, end)
        queued = invalid_phone = duplicates = 0
        for candidate in candidates:
            if phone_digits(candidate.phone_whatsapp) is None:
                invalid_phone += 1
                continue
            reminder = AppointmentReminder(
                appointment_id=candidate.appointment_id,
                patient_id=candidate.patient_id,
                reminder_type=REMINDER_TYPE_WHATSAPP_24H,
                channel=CHANNEL_WHATSAPP,
                status=STATUS_QUEUED,
                scheduled_at=now,
                queued_at=now,
                attempt_count=0,
            )
            try:
                self._repository.add(reminder)
                self._session.commit()
                queued += 1
            except IntegrityError:
                self._session.rollback()
                duplicates += 1
        logger.info(
            "Reminders enqueued",
            extra={
                "event": "reminder.enqueue_completed",
                "window_start": now.isoformat(),
                "window_end": end.isoformat(),
                "candidates": len(candidates),
                "queued": queued,
                "invalid_phone": invalid_phone,
                "duplicates": duplicates,
            },
        )
        return EnqueueResult(now, end, len(candidates), queued, invalid_phone, duplicates)

    # ------------------------------------------------------------------------------------------
    # Worker: procesa la cola
    # ------------------------------------------------------------------------------------------

    def process_queue(self, limit: int = BATCH_SIZE, now: datetime | None = None) -> ProcessResult:
        """Procesa los trabajos vencidos de la cola; el error de uno no detiene a los demás."""
        if self._provider is None or not self._provider.is_configured:
            logger.warning(
                "Reminder provider not configured; queue left untouched",
                extra={"event": "reminder.provider_not_configured"},
            )
            return ProcessResult()
        now = now or utcnow()
        self.recover_stale(now)
        counters = {"claimed": 0, "sent": 0, "skipped": 0, "retried": 0, "failed": 0, "uncertain": 0, "errors": 0}
        for reminder_id in self._repository.list_due_ids(now, limit):
            try:
                if not self._repository.claim(reminder_id, now):
                    self._session.rollback()  # otro worker lo tomó primero
                    continue
                self._session.commit()
                counters["claimed"] += 1
                outcome = self._dispatch(reminder_id, now)
                counters[outcome] += 1
            except Exception:  # noqa: BLE001 - aislamiento: un trabajo no debe detener la cola
                self._session.rollback()
                counters["errors"] += 1
                # El trabajo queda `processing`: si no avanza, `recover_stale` lo marcará `uncertain`.
                logger.exception(
                    "Reminder processing failed",
                    extra={"event": "reminder.processing_error", "reminder_id": reminder_id},
                )
        return ProcessResult(**counters)

    def recover_stale(self, now: datetime) -> int:
        """Marca `uncertain` los trabajos `processing` sin avance: el envío pudo haberse realizado."""
        recovered = 0
        for reminder_id in self._repository.list_stale_ids(now - STALE_PROCESSING):
            reminder = self._repository.get(reminder_id)
            if reminder is None or reminder.status != STATUS_PROCESSING:
                continue
            self._finish(reminder, STATUS_UNCERTAIN, "worker_interrupted", now)
            logger.warning(
                "Interrupted reminder marked uncertain",
                extra={"event": "reminder.recovered_stale", "reminder_id": reminder_id},
            )
            recovered += 1
        return recovered

    def _dispatch(self, reminder_id: int, now: datetime) -> str:
        reminder = self._repository.get(reminder_id)
        assert reminder is not None
        context = self._repository.get_context(reminder.appointment_id, reminder.patient_id)

        skip_reason = self._skip_reason(reminder, context, now)
        if skip_reason is not None:
            self._finish(reminder, STATUS_SKIPPED, skip_reason, now)
            logger.info(
                "Reminder skipped",
                extra={"event": "reminder.skipped", "reminder_id": reminder.id, "reason": skip_reason},
            )
            return "skipped"

        assert context is not None and self._provider is not None
        notification = self._notification_for(context, self._repository.procedure_names(reminder.appointment_id))
        try:
            external_message_id = self._provider.send_reminder(notification)
        except NotificationError as exc:
            return self._handle_error(reminder, exc, now)
        except Exception:  # noqa: BLE001 - no se sabe si el proveedor llegó a enviar
            logger.exception(
                "Unexpected provider failure", extra={"event": "reminder.provider_error", "reminder_id": reminder.id}
            )
            self._finish(reminder, STATUS_UNCERTAIN, "unexpected_error", now)
            return "uncertain"

        reminder.external_message_id = external_message_id
        reminder.sent_at = now
        self._finish(reminder, STATUS_SENT, None, now)
        logger.info("Reminder sent", extra={"event": "reminder.sent", "reminder_id": reminder.id})
        return "sent"

    def _handle_error(self, reminder: AppointmentReminder, exc: NotificationError, now: datetime) -> str:
        if exc.outcome_unknown:
            self._finish(reminder, STATUS_UNCERTAIN, exc.code, now)
            logger.warning(
                "Reminder outcome unknown",
                extra={"event": "reminder.uncertain", "reminder_id": reminder.id, "error": exc.code},
            )
            return "uncertain"
        if exc.retryable and reminder.attempt_count < MAX_ATTEMPTS:
            reminder.next_attempt_at = now + timedelta(seconds=RETRY_BASE_SECONDS * 2 ** (reminder.attempt_count - 1))
            self._finish(reminder, STATUS_QUEUED, exc.code, now)
            logger.warning(
                "Reminder retry scheduled",
                extra={
                    "event": "reminder.retry_scheduled",
                    "reminder_id": reminder.id,
                    "attempt": reminder.attempt_count,
                    "error": exc.code,
                },
            )
            return "retried"
        self._finish(reminder, STATUS_FAILED, exc.code, now)
        logger.error(
            "Reminder failed",
            extra={
                "event": "reminder.failed",
                "reminder_id": reminder.id,
                "attempt": reminder.attempt_count,
                "error": exc.code,
            },
        )
        return "failed"

    def _finish(self, reminder: AppointmentReminder, status: str, error: str | None, now: datetime) -> None:
        reminder.status = status
        reminder.last_error = error
        reminder.locked_at = None
        reminder.updated_at = now
        self._session.commit()

    # ------------------------------------------------------------------------------------------
    # Validaciones del worker y contenido
    # ------------------------------------------------------------------------------------------

    @staticmethod
    def _skip_reason(reminder: AppointmentReminder, context: DispatchContext | None, now: datetime) -> str | None:
        """Motivo por el que ya no procede enviar; `None` si todo sigue en regla."""
        if reminder.external_message_id is not None:
            return "already_sent"
        if context is None:
            return "appointment_not_found"
        appointment, patient, person = context.appointment, context.patient, context.person
        if appointment.status != STATUS_CONFIRMED:
            return "appointment_not_confirmed"  # cancelada, completada o pendiente
        if not patient.is_active or not person.is_active:
            return "patient_inactive"
        if not patient.allows_reminders:
            return "no_consent"
        if phone_digits(person.phone_whatsapp) is None:
            return "invalid_phone"
        if appointment.starts_at < now:
            return "appointment_past"
        if appointment.starts_at >= reminder.scheduled_at + WINDOW:
            return "appointment_outside_window"  # p. ej. reprogramada a otra fecha
        return None

    def _notification_for(self, context: DispatchContext, procedure_names: list[str]) -> ReminderNotification:
        appointment, person = context.appointment, context.person
        local = appointment.starts_at.astimezone(self._time_zone)
        names = list(dict.fromkeys(procedure_names))  # sin repetidos, conservando el orden
        reason = ", ".join(names) or appointment.reason or NEUTRAL_REASON
        return ReminderNotification(
            recipient=phone_digits(person.phone_whatsapp) or "",
            patient_name=_clean(f"{person.first_name} {person.last_name}"),
            appointment_date=local.strftime("%d/%m/%Y"),
            appointment_time=local.strftime("%H:%M"),
            reason=_clean(reason)[:MAX_REASON_LENGTH] or NEUTRAL_REASON,
        )

    # ------------------------------------------------------------------------------------------
    # Contexto para quien atiende la respuesta del paciente (el agente)
    # ------------------------------------------------------------------------------------------

    def recent_for_contact(self, person_id: int, contact_id: str | None, now: datetime | None = None) -> datetime | None:
        """Inicio (hora local) de la cita recordada hace poco a este contacto; `None` si no hay.

        Exige que el número que escribe sea el que recibió el recordatorio: no revela la cita a otro contacto.
        """
        now = now or utcnow()
        found = self._repository.latest_sent(person_id, now - REPLY_CONTEXT, now)
        if found is None or contact_id is None or phone_digits(found[1]) != contact_id:
            return None
        return found[0].astimezone(self._time_zone)

    # ------------------------------------------------------------------------------------------
    # Confirmación de entrega (la llama el webhook de WhatsApp)
    # ------------------------------------------------------------------------------------------

    def apply_delivery_status(self, external_message_id: str, provider_status: str) -> bool:
        """Aplica un estado de entrega al recordatorio con ese identificador; `False` si no es de un recordatorio.

        `sent` ya está registrado y un estado atrasado nunca degrada uno posterior.
        """
        reminder = self._repository.find_by_external_id(external_message_id)
        if reminder is None:
            return False
        if provider_status in DELIVERY_CONFIRMED and reminder.status == STATUS_SENT:
            reminder.status = STATUS_DELIVERED
        elif provider_status == "failed" and reminder.status == STATUS_SENT:
            reminder.status = STATUS_FAILED
            reminder.last_error = "delivery_failed"
        else:
            return True
        self._session.commit()
        logger.info(
            "Reminder delivery status applied",
            extra={"event": "reminder.delivery_status", "reminder_id": reminder.id, "status": reminder.status},
        )
        return True
