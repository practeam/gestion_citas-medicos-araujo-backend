from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin
from app.shared.database.types import UTCDateTime


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversation"
    __table_args__ = (
        CheckConstraint("handler IN ('ai', 'staff')", name="handler_valid"),
        # Una sola conversación abierta por contacto y canal (spec 19): protege al webhook de las carreras
        # entre entregas simultáneas del mismo contacto, no solo la consulta previa.
        Index(
            "uq_conversation_open_contact",
            "channel",
            "external_contact_id",
            unique=True,
            sqlite_where=text("status = 'open' AND external_contact_id IS NOT NULL"),
            postgresql_where=text("status = 'open' AND external_contact_id IS NOT NULL"),
        ),
        # Bandeja: orden por actividad reciente con paginación por cursor (last_message_at, id).
        Index("ix_conversation_last_message_at_id", "last_message_at", "id"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="RESTRICT"))
    channel: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30))
    started_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=text("CURRENT_TIMESTAMP")
    )
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Identificador del contacto en el canal: `wa_id` de WhatsApp o, si el usuario oculta su número,
    # su BSUID. Es el identificador con el que el proveedor reconoce al contacto.
    external_contact_id: Mapped[str | None] = mapped_column(String(64))
    # Actividad: ordena la bandeja (`last_message_at`) y define la ventana de atención de 24 h de
    # WhatsApp (`last_inbound_at` = último mensaje recibido del contacto).
    last_message_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_inbound_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Responsable (spec 29): `ai` responde el agente; `staff` responde el personal. Las filas anteriores
    # a la spec quedan en `staff`, que conserva el comportamiento manual.
    handler: Mapped[str] = mapped_column(String(10), server_default="staff")
    # Derivación pendiente de atención humana: instante y motivo (lista cerrada de la spec 29 §6.4).
    handoff_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    handoff_reason: Mapped[str | None] = mapped_column(String(30))
