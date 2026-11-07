import logging
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy.orm import Session

from app.modules.conversations.models.message_media_model import MessageMedia
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.services.message_service import MessageService
from app.modules.whatsapp.clients.whatsapp_client import WhatsAppClient
from app.modules.whatsapp.whatsapp_constants import (
    MEDIA_RULES,
    base_mime,
    extension_for,
    kind_for_mime,
)
from app.modules.whatsapp.whatsapp_exceptions import (
    MediaNotFoundError,
    MediaUnavailableError,
    WhatsAppApiError,
)
from app.shared.storage.r2_storage import R2Storage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoredFile:
    content: bytes
    mime_type: str
    file_name: str | None


def build_storage_key(conversation_id: int, message_id: int, kind: str, mime_type: str) -> str:
    """Clave segura del objeto: la estructura la fijamos nosotros y el nombre es aleatorio.

    Nunca se usa el nombre de archivo que envía el usuario o el contacto (evita colisiones, rutas
    relativas y nombres adivinables); el nombre original se conserva solo como metadato.
    """
    name = f"{uuid4().hex}{extension_for(kind, mime_type)}"
    return f"whatsapp/conversations/{conversation_id}/messages/{message_id}/{name}"


class MediaService:
    """Descarga los archivos recibidos de WhatsApp a R2 y los entrega bajo control del backend."""

    def __init__(self, session: Session, client: WhatsAppClient, storage: R2Storage) -> None:
        self._client = client
        self._storage = storage
        self._messages = MessageService(session)

    def ingest_inbound(self, message: Message) -> bool:
        """Guarda en R2 el adjunto pendiente de un mensaje entrante. Devuelve si quedó almacenado.

        Es seguro repetirlo: si ya está almacenado no hace nada. Se invoca al recibir el mensaje, al
        reentregarse el webhook y al pedir el archivo, lo que da reintentos controlados sin duplicar
        mensajes ni objetos (cada intento fallido no deja nada en R2).
        """
        media = message.media
        if media is None or media.is_stored or not media.external_media_id:
            return media is not None and media.is_stored

        kind = kind_for_mime(media.mime_type)
        if kind is None:
            return False
        max_bytes = MEDIA_RULES[kind][0]

        descriptor = self._client.get_media(media.external_media_id)  # la URL de Meta dura 5 minutos
        if descriptor.file_size is not None and descriptor.file_size > max_bytes:
            logger.warning(
                "Inbound media over the size limit",
                extra={"event": "whatsapp.media_too_large", "message_id": message.id},
            )
            return False
        if base_mime(descriptor.mime_type) != base_mime(media.mime_type):
            logger.warning(
                "Inbound media MIME mismatch",
                extra={"event": "whatsapp.media_mime_mismatch", "message_id": message.id},
            )
            return False

        content = self._client.download_media(descriptor.url, max_bytes)
        key = build_storage_key(message.conversation_id, message.id, kind, media.mime_type)
        self._storage.upload(key, content, base_mime(media.mime_type))
        self._messages.update_media(media, key, len(content))
        logger.info(
            "Inbound media stored",
            extra={"event": "whatsapp.media_stored", "message_id": message.id, "size_bytes": len(content)},
        )
        return True

    def try_ingest_inbound(self, message: Message) -> None:
        """Como `ingest_inbound`, pero un fallo no interrumpe el webhook: queda pendiente y se reintenta."""
        try:
            self.ingest_inbound(message)
        except Exception as exc:  # noqa: BLE001 - el mensaje ya está guardado; el adjunto se reintentará
            logger.warning(
                "Inbound media pending",
                extra={"event": "whatsapp.media_pending", "message_id": message.id, "error": type(exc).__name__},
            )

    def get_file(self, conversation_id: int, message_id: int) -> StoredFile:
        """Contenido del adjunto para servirlo al frontend; recupera de WhatsApp si aún estaba pendiente."""
        message = self._messages.get(conversation_id, message_id)  # 404 si no existe en esa conversación
        media: MessageMedia | None = message.media
        if media is None:
            raise MediaNotFoundError()
        if not media.is_stored:
            try:
                stored = self.ingest_inbound(message)
            except WhatsAppApiError as exc:  # p. ej. el identificador caducó (7 días)
                raise MediaUnavailableError() from exc
            if not stored:
                raise MediaUnavailableError()
        return StoredFile(
            content=self._storage.download(media.storage_key),
            mime_type=media.mime_type,
            file_name=media.file_name,
        )
