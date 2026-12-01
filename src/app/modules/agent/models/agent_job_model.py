from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.agent.agent_constants import STATUSES
from app.shared.database.base import Base, TimestampMixin
from app.shared.database.types import UTCDateTime

_STATUS_LIST = ", ".join(f"'{status}'" for status in STATUSES)


class AgentJob(TimestampMixin, Base):
    """Trabajo de la cola persistente del agente: responder a una conversación (spec 29 §6.1)."""

    __tablename__ = "agent_job"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_LIST})", name="status_valid"),
        CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
        # A lo sumo un trabajo pendiente o en curso por conversación: agrupa las ráfagas de mensajes.
        Index(
            "uq_agent_job_active_conversation",
            "conversation_id",
            unique=True,
            sqlite_where=text("status IN ('queued', 'processing')"),
            postgresql_where=text("status IN ('queued', 'processing')"),
        ),
        Index("ix_agent_job_status_next_attempt_at", "status", "next_attempt_at"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversation.id", ondelete="RESTRICT"))
    # Último mensaje entrante que originó (o amplió) el trabajo.
    trigger_message_id: Mapped[int] = mapped_column(ForeignKey("message.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(20))
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    locked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(String(255))  # código o motivo; nunca contenido de mensajes
