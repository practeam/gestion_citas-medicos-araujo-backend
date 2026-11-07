from sqlalchemy import BigInteger, ForeignKey, Identity, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin


class MessageMedia(TimestampMixin, Base):
    """Archivo adjunto de un mensaje (imagen, audio o documento). El binario vive en Cloudflare R2.

    WhatsApp admite un único adjunto por mensaje, por eso `message_id` es único. Mientras
    `storage_key` es `NULL` el archivo aún no se guardó en R2 (descarga pendiente o fallida).
    """

    __tablename__ = "message_media"
    __table_args__ = (Index("uq_message_media_message_id", "message_id", unique=True),)

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("message.id", ondelete="RESTRICT"))
    # Identificador del archivo en WhatsApp: permite reintentar la descarga (caduca a los 7 días).
    external_media_id: Mapped[str | None] = mapped_column(String(255))
    # Clave del objeto en R2; nunca una URL pública ni una URL temporal de Meta.
    storage_key: Mapped[str | None] = mapped_column(String(512))
    mime_type: Mapped[str] = mapped_column(String(100))
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger)

    @property
    def is_stored(self) -> bool:
        return self.storage_key is not None
