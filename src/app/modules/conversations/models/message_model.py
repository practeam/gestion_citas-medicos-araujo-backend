from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.conversations.models.message_media_model import MessageMedia
from app.shared.database.base import Base, TimestampMixin
from app.shared.database.types import UTCDateTime


class Message(TimestampMixin, Base):
    __tablename__ = "message"
    __table_args__ = (
        CheckConstraint("direction IN ('inbound', 'outbound')", name="direction_valid"),
        CheckConstraint("sender_type IN ('person', 'ai', 'staff')", name="sender_type_valid"),
        # Historial paginado por cursor (created_at, id) dentro de una conversación.
        Index("ix_message_conversation_id_created_at_id", "conversation_id", "created_at", "id"),
        # El `wamid` de WhatsApp es único globalmente: garantiza la idempotencia del webhook en la base.
        Index(
            "uq_message_external_message_id",
            "external_message_id",
            unique=True,
            sqlite_where=text("external_message_id IS NOT NULL"),
            postgresql_where=text("external_message_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversation.id", ondelete="RESTRICT")
    )
    direction: Mapped[str] = mapped_column(String(10))
    sender_type: Mapped[str] = mapped_column(String(20))
    # Texto del mensaje; para multimedia, el pie de foto (cadena vacía si no tiene).
    content: Mapped[str] = mapped_column(Text)
    message_type: Mapped[str] = mapped_column(String(30), server_default="text")
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    delivery_status: Mapped[str] = mapped_column(String(30))
    external_message_id: Mapped[str | None] = mapped_column(String(255))

    media: Mapped[MessageMedia | None] = relationship(lazy="selectin", uselist=False)
