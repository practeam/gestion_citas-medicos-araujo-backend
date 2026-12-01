"""Decide si un mensaje entrante debe encolar un trabajo del agente (spec 29 §5)."""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.agent.agent_constants import STATUS_QUEUED
from app.modules.agent.models.agent_job_model import AgentJob
from app.modules.agent.repositories.agent_job_repository import AgentJobRepository
from app.modules.conversations.conversation_constants import DIRECTION_INBOUND, HANDLER_AI, STATUS_OPEN
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.repositories.conversation_repository import ConversationRepository
from app.modules.conversations.repositories.message_repository import MessageRepository

logger = logging.getLogger(__name__)


class AgentDispatchService:
    """Implementa `InboundMessageListener`: solo encola, nunca ejecuta el modelo."""

    def __init__(self, session: Session, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._jobs = AgentJobRepository(session)
        self._conversations = ConversationRepository(session)

    def on_inbound_message(self, conversation: Conversation, message: Message) -> None:
        if self.is_agent_conversation(conversation):
            self.enqueue(conversation.id, message.id)

    def is_agent_conversation(self, conversation: Conversation) -> bool:
        """Condiciones de la spec 29 §5.1 (se vuelven a comprobar al ejecutar el trabajo)."""
        return (
            self._settings.agent_enabled
            and conversation.status == STATUS_OPEN
            and conversation.handler == HANDLER_AI
            and not self._conversations.has_active_assignment(conversation.id)
        )

    def enqueue(self, conversation_id: int, trigger_message_id: int) -> AgentJob | None:
        """Crea el trabajo o, si ya hay uno pendiente, lo amplía (agrupa las ráfagas y reinicia la espera).

        Si hay uno `processing`, no se crea otro: al terminar, el worker vuelve a encolar si llegaron
        mensajes posteriores (spec 29 §6.2).
        """
        due = datetime.now(timezone.utc) + timedelta(seconds=self._settings.agent_debounce_seconds)
        existing = self._jobs.find_active(conversation_id)
        if existing is not None:
            if existing.status == STATUS_QUEUED and trigger_message_id > existing.trigger_message_id:
                existing.trigger_message_id = trigger_message_id
                existing.next_attempt_at = due
                self._jobs.add(existing)
                self._session.commit()
            return existing
        job = AgentJob(
            conversation_id=conversation_id,
            trigger_message_id=trigger_message_id,
            status=STATUS_QUEUED,
            attempt_count=0,
            next_attempt_at=due,
        )
        try:
            self._jobs.add(job)
            self._session.commit()
        except IntegrityError:
            self._session.rollback()  # otra entrega simultánea creó el trabajo
            return self._jobs.find_active(conversation_id)
        logger.info(
            "Agent job enqueued",
            extra={"event": "agent.job_enqueued", "conversation_id": conversation_id, "job_id": job.id},
        )
        return job

    def resume(self, conversation: Conversation) -> None:
        """La conversación vuelve a la IA: si el contacto quedó sin respuesta, se encola un trabajo."""
        latest = MessageRepository(self._session).recent(conversation.id, 1)
        if latest and latest[-1].direction == DIRECTION_INBOUND and self.is_agent_conversation(conversation):
            self.enqueue(conversation.id, latest[-1].id)
