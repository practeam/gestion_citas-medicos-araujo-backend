"""Ejecuta los trabajos del agente de punta a punta (spec 29 §6.3 a §6.5).

Cada transición de estado se confirma en su propia transacción: un fallo nunca deja un trabajo a medias
sin rastro. El servicio no conoce a Strands ni a WhatsApp: usa `ConversationAgent` y `ReplySender`.
"""

import dataclasses
import logging
from datetime import datetime, timedelta, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.agent.agent_constants import (
    BATCH_SIZE,
    MAX_REPLY_LENGTH,
    RETRY_BASE_SECONDS,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_SKIPPED,
    TEXT_AGENT_ERROR,
    TEXT_HANDOFF_DEFAULT,
    TEXT_RATE_LIMIT,
    TEXT_UNSUPPORTED_MEDIA,
)
from app.modules.agent.models.agent_job_model import AgentJob
from app.modules.agent.repositories.agent_job_repository import AgentJobRepository
from app.modules.agent.runtime.context_builder import build_input
from app.modules.agent.runtime.conversation_agent import AgentResult, ConversationAgent
from app.modules.agent.runtime.prompts import build_system_prompt, reminder_section
from app.modules.agent.services.agent_context_service import AgentContextService
from app.modules.agent.services.agent_dispatch_service import AgentDispatchService
from app.modules.clinics.services.clinic_service import ClinicService
from app.modules.conversations.conversation_constants import (
    DIRECTION_INBOUND,
    HANDOFF_AGENT_ERROR,
    HANDOFF_REPEATED_FAILURE,
    HANDOFF_UNSUPPORTED_MEDIA,
    MESSAGE_TYPE_TEXT,
    SENDER_AI,
)
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.services.conversation_service import ConversationService
from app.modules.conversations.services.message_service import MessageService
from app.modules.reminders.services.reminder_service import ReminderService

logger = logging.getLogger(__name__)

RATE_WINDOW = timedelta(hours=1)
SUPERSEDED = "superseded"  # respuesta descartada porque llegaron mensajes nuevos


class ReplySender(Protocol):
    """Envía un texto al contacto como `ai` y lo registra en la conversación."""

    def send_text(self, conversation_id: int, text: str) -> None: ...


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AgentRunService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        agent: ConversationAgent,
        sender: ReplySender,
        prompt_sections: list[str] | None = None,
    ) -> None:
        self._prompt_sections = prompt_sections or []
        self._session = session
        self._settings = settings
        self._agent = agent
        self._sender = sender
        self._jobs = AgentJobRepository(session)
        self._conversations = ConversationService(session)
        self._messages = MessageService(session)
        self._dispatch = AgentDispatchService(session, settings)
        self._context = AgentContextService(session)
        self._reminders = ReminderService(session, time_zone=settings.app_timezone)

    # --- cola ---------------------------------------------------------------------------------

    def process_queue(self) -> int:
        """Recupera trabajos huérfanos y procesa los vencidos. Devuelve cuántos tomó."""
        self.recover_stale()
        claimed = 0
        for job_id in self._jobs.list_due_ids(utcnow(), BATCH_SIZE):
            if not self._jobs.claim(job_id, utcnow()):
                self._session.rollback()
                continue  # otro worker lo tomó
            self._session.commit()
            claimed += 1
            try:
                self.run_job(job_id)
            except Exception:  # noqa: BLE001 - un trabajo defectuoso no detiene a los demás
                self._session.rollback()
                logger.exception("Agent job crashed", extra={"event": "agent.job_failed", "job_id": job_id})
                self._finish(job_id, STATUS_FAILED, "unexpected_error")
        return claimed

    def recover_stale(self) -> int:
        """Los trabajos `processing` sin avance (worker caído) vuelven a `queued`."""
        cutoff = utcnow() - timedelta(seconds=self._settings.agent_lock_timeout_seconds)
        recovered = 0
        for job_id in self._jobs.list_stale_ids(cutoff):
            job = self._jobs.get(job_id)
            if job is None:
                continue
            job.status = STATUS_QUEUED
            job.locked_at = None
            job.next_attempt_at = utcnow()
            self._jobs.add(job)
            recovered += 1
        self._session.commit()
        return recovered

    def recover_orphans(self) -> int:
        """Encola las conversaciones de la IA con un mensaje entrante sin respuesta (enganche fallido)."""
        before = utcnow() - timedelta(seconds=self._settings.agent_orphan_after_seconds)
        count = 0
        for conversation_id, message_id in self._jobs.find_orphans(before, BATCH_SIZE):
            if self._dispatch.enqueue(conversation_id, message_id) is not None:
                count += 1
                logger.info(
                    "Orphan conversation re-enqueued",
                    extra={"event": "agent.orphan_recovered", "conversation_id": conversation_id},
                )
        return count

    # --- un trabajo ---------------------------------------------------------------------------

    def run_job(self, job_id: int) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        conversation = self._conversations.get(job.conversation_id)
        logger.info(
            "Agent job started",
            extra={
                "event": "agent.job_started",
                "job_id": job.id,
                "conversation_id": conversation.id,
                "attempt": job.attempt_count,
            },
        )

        if not self._dispatch.is_agent_conversation(conversation):
            return self._skip(job, "not_agent_conversation")

        previous = self._jobs.previous(job)
        messages = self._unanswered_last(
            self._messages.recent(conversation.id, self._settings.agent_history_messages), previous
        )
        data = build_input(messages)
        if data is None:
            return self._skip(job, "nothing_to_answer")
        data = dataclasses.replace(data, conversation_id=conversation.id)
        last = messages[-1]
        job.trigger_message_id = last.id  # hasta dónde cubre este turno; lo usa el trabajo siguiente

        # Reglas fijas que no dependen del modelo (spec 29 §6.4).
        if last.message_type != MESSAGE_TYPE_TEXT:
            return self._reply_and_handoff(
                job, conversation, last.id, TEXT_UNSUPPORTED_MEDIA, HANDOFF_UNSUPPORTED_MEDIA
            )
        if not last.content.strip():
            return self._skip(job, "empty_message")
        recent_replies = self._messages.count_outbound_since(conversation.id, SENDER_AI, utcnow() - RATE_WINDOW)
        if recent_replies >= self._settings.agent_max_replies_per_hour:
            return self._reply_and_handoff(job, conversation, last.id, TEXT_RATE_LIMIT, HANDOFF_REPEATED_FAILURE)

        started = utcnow()
        changes_before = self._context.change_marker(conversation.id)
        try:
            system_prompt = build_system_prompt(
                self._clinic_name(),
                datetime.now(ZoneInfo(self._settings.app_timezone)),
                [*self._prompt_sections, *self._reminder_context(conversation)],
            )
            result = self._agent.run(data, system_prompt)
            if not result.reply_text and not result.handoff:
                raise ValueError("empty_reply")
        except Exception as exc:  # noqa: BLE001 - se reintenta o se deriva; nunca se pierde la conversación
            self._session.rollback()
            return self._on_model_error(job, conversation, last.id, exc)
        elapsed_ms = int((utcnow() - started).total_seconds() * 1000)

        # Segunda comprobación: el personal pudo tomar la conversación mientras el modelo trabajaba.
        self._session.refresh(conversation)
        if not self._dispatch.is_agent_conversation(conversation):
            logger.info(
                "Agent reply discarded",
                extra={"event": "agent.reply_discarded", "job_id": job.id, "conversation_id": conversation.id},
            )
            return self._skip(job, "handler_changed")

        if self._is_superseded(previous, conversation.id, last.id, result, changes_before):
            self._skip(job, SUPERSEDED)
            return self._requeue_if_new_messages(conversation.id, last.id)

        self._deliver(job, conversation, last.id, result, elapsed_ms)

    @staticmethod
    def _unanswered_last(messages: list[Message], previous: AgentJob | None) -> list[Message]:
        """Deja al final los mensajes que llegaron durante el turno anterior y que su respuesta no cubrió.

        En el historial quedan antes de esa respuesta, así que parecerían ya contestados.
        """
        if previous is None or not messages or messages[-1].sender_type != SENDER_AI:
            return messages
        pending = [m for m in messages if m.direction == DIRECTION_INBOUND and m.id > previous.trigger_message_id]
        return [m for m in messages if m not in pending] + pending

    def _is_superseded(
        self,
        previous: AgentJob | None,
        conversation_id: int,
        covered_id: int,
        result: AgentResult,
        changes_before: tuple,
    ) -> bool:
        """El contacto escribió mientras el modelo trabajaba: la respuesta ya no corresponde (spec 32).

        Se envía igualmente si deriva a personal, si el turno agendó o cambió una cita (el paciente debe
        enterarse) o si ya se descartó la anterior: quien escribe sin parar no puede quedarse sin respuesta.
        """
        return (
            not result.handoff
            and self._messages.has_inbound_after(conversation_id, covered_id)
            and self._context.change_marker(conversation_id) == changes_before
            and (previous is None or previous.last_error != SUPERSEDED)
        )

    # --- entrega ------------------------------------------------------------------------------

    def _deliver(
        self, job: AgentJob, conversation: Conversation, covered_id: int, result: AgentResult, elapsed_ms: int
    ) -> None:
        text = (result.reply_text or (TEXT_HANDOFF_DEFAULT if result.handoff else "")).strip()[:MAX_REPLY_LENGTH]
        try:
            self._sender.send_text(conversation.id, text)
        except Exception as exc:  # noqa: BLE001 - p. ej. ventana de 24 h cerrada o número inválido
            self._session.rollback()
            logger.error(
                "Agent reply could not be sent",
                extra={"event": "agent.send_failed", "job_id": job.id, "error": type(exc).__name__},
            )
            self._handoff(conversation.id, HANDOFF_AGENT_ERROR)
            return self._finish(job.id, STATUS_FAILED, type(exc).__name__)
        logger.info(
            "Agent reply sent",
            extra={"event": "agent.reply_sent", "job_id": job.id, "conversation_id": conversation.id, "duration_ms": elapsed_ms},
        )
        if result.handoff:
            self._handoff(conversation.id, result.handoff_reason or "other")
        self._finish(job.id, STATUS_COMPLETED, None)
        if not result.handoff:
            self._requeue_if_new_messages(conversation.id, covered_id)

    def _reply_and_handoff(
        self, job: AgentJob, conversation: Conversation, covered_id: int, text: str, reason: str
    ) -> None:
        """Respuesta fija + derivación, sin invocar al modelo."""
        try:
            self._sender.send_text(conversation.id, text)
        except Exception as exc:  # noqa: BLE001
            self._session.rollback()
            logger.error(
                "Agent reply could not be sent",
                extra={"event": "agent.send_failed", "job_id": job.id, "error": type(exc).__name__},
            )
        self._handoff(conversation.id, reason)
        self._finish(job.id, STATUS_COMPLETED, None)

    def _on_model_error(self, job: AgentJob, conversation: Conversation, covered_id: int, exc: Exception) -> None:
        error = type(exc).__name__ if not isinstance(exc, ValueError) else str(exc)
        logger.error(
            "Agent model error",
            extra={"event": "agent.model_error", "job_id": job.id, "conversation_id": conversation.id, "error": error},
        )
        job = self._jobs.get(job.id) or job
        if job.attempt_count < self._settings.agent_max_attempts:
            delay = RETRY_BASE_SECONDS * 2 ** max(job.attempt_count - 1, 0)
            job.status = STATUS_QUEUED
            job.locked_at = None
            job.next_attempt_at = utcnow() + timedelta(seconds=delay)
            job.last_error = error[:255]
            self._jobs.add(job)
            self._session.commit()
            return
        # Reintentos agotados: la conversación pasa a una persona y el usuario recibe una disculpa.
        try:
            self._sender.send_text(conversation.id, TEXT_AGENT_ERROR)
        except Exception:  # noqa: BLE001
            self._session.rollback()
        self._handoff(conversation.id, HANDOFF_AGENT_ERROR)
        self._finish(job.id, STATUS_FAILED, error)

    # --- utilidades ---------------------------------------------------------------------------

    def _handoff(self, conversation_id: int, reason: str) -> None:
        self._conversations.request_handoff(self._conversations.get(conversation_id), reason)

    def _requeue_if_new_messages(self, conversation_id: int, covered_id: int) -> None:
        """Llegaron mensajes mientras el agente trabajaba: se encola otro trabajo (spec 29 §6.2)."""
        if not self._messages.has_inbound_after(conversation_id, covered_id):
            return
        conversation = self._conversations.get(conversation_id)
        latest = self._messages.recent(conversation_id, 1)
        if latest and self._dispatch.is_agent_conversation(conversation):
            self._dispatch.enqueue(conversation_id, latest[-1].id)

    def _skip(self, job: AgentJob, reason: str) -> None:
        logger.info(
            "Agent job skipped",
            extra={"event": "agent.job_skipped", "job_id": job.id, "reason": reason},
        )
        self._finish(job.id, STATUS_SKIPPED, reason)

    def _finish(self, job_id: int, status: str, error: str | None) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        job.status = status
        job.locked_at = None
        job.last_error = error[:255] if error else None
        self._jobs.add(job)
        self._session.commit()

    def _reminder_context(self, conversation: Conversation) -> list[str]:
        starts_at = self._reminders.recent_for_contact(conversation.person_id, conversation.external_contact_id)
        return [reminder_section(starts_at)] if starts_at else []

    def _clinic_name(self) -> str:
        clinics, _ = ClinicService(self._session).list(None, True, "id", "asc", 1, 1)
        return clinics[0].name if clinics else self._settings.app_name
