"""Persistencia de la cola del agente.

Excepción documentada a «un módulo no importa los modelos de otro» (igual que `reminders`): la búsqueda de
conversaciones huérfanas lee `conversation` y `message` con `JOIN`, para no hacer una consulta por conversación.
Solo escribe en `agent_job`.
"""

from datetime import datetime

from sqlalchemy import and_, exists, select, update
from sqlalchemy.orm import Session

from app.modules.agent.agent_constants import ACTIVE_STATUSES, STATUS_PROCESSING, STATUS_QUEUED
from app.modules.agent.models.agent_job_model import AgentJob
from app.modules.conversations.conversation_constants import DIRECTION_INBOUND, HANDLER_AI, STATUS_OPEN
from app.modules.conversations.models.conversation_assignment_model import ConversationAssignment
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.models.message_model import Message


class AgentJobRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, job_id: int) -> AgentJob | None:
        return self._session.get(AgentJob, job_id)

    def add(self, job: AgentJob) -> None:
        self._session.add(job)
        self._session.flush()

    def find_active(self, conversation_id: int) -> AgentJob | None:
        return self._session.scalars(
            select(AgentJob).where(
                AgentJob.conversation_id == conversation_id, AgentJob.status.in_(ACTIVE_STATUSES)
            )
        ).first()

    def previous(self, job: AgentJob) -> AgentJob | None:
        """El trabajo anterior de la misma conversación."""
        return self._session.scalars(
            select(AgentJob)
            .where(AgentJob.conversation_id == job.conversation_id, AgentJob.id < job.id)
            .order_by(AgentJob.id.desc())
            .limit(1)
        ).first()

    def list_due_ids(self, now: datetime, limit: int) -> list[int]:
        return list(
            self._session.scalars(
                select(AgentJob.id)
                .where(
                    AgentJob.status == STATUS_QUEUED,
                    (AgentJob.next_attempt_at.is_(None)) | (AgentJob.next_attempt_at <= now),
                )
                .order_by(AgentJob.next_attempt_at, AgentJob.id)
                .limit(limit)
            )
        )

    def claim(self, job_id: int, now: datetime) -> bool:
        """Toma el trabajo de forma atómica: solo una sesión puede pasarlo de `queued` a `processing`."""
        result = self._session.execute(
            update(AgentJob)
            .where(AgentJob.id == job_id, AgentJob.status == STATUS_QUEUED)
            .values(
                status=STATUS_PROCESSING,
                locked_at=now,
                attempt_count=AgentJob.attempt_count + 1,
                updated_at=now,
            )
        )
        return result.rowcount == 1

    def list_stale_ids(self, locked_before: datetime) -> list[int]:
        return list(
            self._session.scalars(
                select(AgentJob.id).where(
                    AgentJob.status == STATUS_PROCESSING, AgentJob.locked_at < locked_before
                )
            )
        )

    def find_orphans(self, answered_before: datetime, limit: int) -> list[tuple[int, int]]:
        """Conversaciones de la IA cuyo último mensaje es entrante, sin respuesta ni trabajo que lo cubra.

        Devuelve `(conversation_id, id del último mensaje)`. Cubre un enganche del webhook que falló.
        """
        last_message_id = (
            select(Message.id)
            .where(Message.conversation_id == Conversation.id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(1)
            .correlate(Conversation)
            .scalar_subquery()
        )
        last = select(Conversation.id.label("conversation_id"), last_message_id.label("message_id")).where(
            Conversation.status == STATUS_OPEN, Conversation.handler == HANDLER_AI
        ).subquery()
        covered = exists().where(
            AgentJob.conversation_id == last.c.conversation_id,
            (AgentJob.trigger_message_id >= last.c.message_id) | AgentJob.status.in_(ACTIVE_STATUSES),
        )
        no_assignment = ~exists().where(
            ConversationAssignment.conversation_id == last.c.conversation_id,
            ConversationAssignment.ended_at.is_(None),
        )
        rows = self._session.execute(
            select(last.c.conversation_id, last.c.message_id)
            .join(Message, Message.id == last.c.message_id)
            .where(
                and_(
                    Message.direction == DIRECTION_INBOUND,
                    Message.created_at < answered_before,
                    ~covered,
                    no_assignment,
                )
            )
            .order_by(last.c.message_id)
            .limit(limit)
        ).all()
        return [(row[0], row[1]) for row in rows]
