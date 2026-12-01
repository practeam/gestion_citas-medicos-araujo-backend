from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Identity, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.agent.agent_constants import IDENTITY_STATUSES
from app.shared.database.base import Base, TimestampMixin

_IDENTITY_LIST = ", ".join(f"'{status}'" for status in IDENTITY_STATUSES)


class ConversationAgentContext(TimestampMixin, Base):
    """Estado del agente en una conversación: a qué paciente atiende y su nivel de verificación (spec 30 §8).

    Solo lo escriben las herramientas del agente, nunca el modelo.
    """

    __tablename__ = "conversation_agent_context"
    __table_args__ = (
        CheckConstraint(f"identity_status IN ({_IDENTITY_LIST})", name="identity_status_valid"),
        CheckConstraint("verification_attempts >= 0", name="verification_attempts_non_negative"),
        CheckConstraint("bookings_today >= 0", name="bookings_today_non_negative"),
        CheckConstraint("changes_today >= 0", name="changes_today_non_negative"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversation.id", ondelete="RESTRICT"), unique=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patient.id", ondelete="RESTRICT"))
    identity_status: Mapped[str] = mapped_column(String(30), server_default="unidentified")
    # Persona encontrada por DNI que aún debe verificarse.
    pending_person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id", ondelete="RESTRICT"))
    verification_attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    verification_locked: Mapped[bool] = mapped_column(Boolean, server_default=false())
    # Tope de citas que el agente puede crear por conversación y día (spec 30 §10).
    bookings_day: Mapped[date | None] = mapped_column(Date)
    bookings_today: Mapped[int] = mapped_column(Integer, server_default="0")
    # Tope de cancelaciones y reprogramaciones por conversación y día (spec 31 §7).
    changes_day: Mapped[date | None] = mapped_column(Date)
    changes_today: Mapped[int] = mapped_column(Integer, server_default="0")
