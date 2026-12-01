import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.conversations.conversation_constants import (
    DELIVERY_FAILED,
    DELIVERY_QUEUED,
    DELIVERY_RANK,
    DELIVERY_READ,
    DELIVERY_RECEIVED,
    DELIVERY_SENT,
    DIRECTION_INBOUND,
    DIRECTION_OUTBOUND,
    MESSAGE_TYPE_TEXT,
    RECENT_WINDOW,
    SENDER_PERSON,
)
from app.modules.conversations.conversation_exceptions import (
    MessageDeliveryNotApplicableError,
    MessageNotFoundError,
)
from app.modules.conversations.models.message_media_model import MessageMedia
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.repositories.message_media_repository import MessageMediaRepository
from app.modules.conversations.repositories.message_repository import MessageRepository
from app.modules.conversations.services.conversation_service import ConversationService, utcnow
from app.shared.pagination.cursor import build_cursor_page, decode_cursor
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MediaInfo:
    """Metadatos de un adjunto al registrar un mensaje (el binario nunca pasa por la base de datos)."""

    mime_type: str
    file_name: str | None = None
    file_size_bytes: int | None = None
    external_media_id: str | None = None
    storage_key: str | None = None


def next_delivery_status(current: str, target: str) -> str:
    """Estado resultante de un evento de entrega de un mensaje saliente (idempotente).

    Avanza `queued → sent → delivered → read`; `failed` solo desde `queued` o `sent`. Un evento
    repetido, atrasado o posterior a un estado final no degrada ni cambia el estado actual.
    """
    if target == current or current in (DELIVERY_READ, DELIVERY_FAILED):
        return current
    if target == DELIVERY_FAILED:
        return DELIVERY_FAILED if current in (DELIVERY_QUEUED, DELIVERY_SENT) else current
    return target if DELIVERY_RANK[target] > DELIVERY_RANK[current] else current


class MessageService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = MessageRepository(session)
        self._media = MessageMediaRepository(session)
        self._conversations = ConversationService(session)

    def list(
        self,
        conversation_id: int,
        direction: str | None,
        sender_type: str | None,
        delivery_status: str | None,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Message], int]:
        self._conversations.get(conversation_id)
        return self._repository.list(
            conversation_id, direction, sender_type, delivery_status, order, (page - 1) * page_size, page_size
        )

    def history(
        self, conversation_id: int, limit: int, cursor: str | None
    ) -> tuple[list[Message], str | None, bool]:
        """Historial paginado por cursor, devuelto en orden cronológico (de más antiguo a más reciente).

        Sin cursor entrega los mensajes de las últimas 24 horas; con `next_cursor` el cliente va
        retrocediendo hacia mensajes más antiguos.
        """
        self._conversations.get(conversation_id)
        before = decode_cursor(cursor) if cursor else None
        window_start = None if before else utcnow() - RECENT_WINDOW
        rows = self._repository.history(conversation_id, before, window_start, limit + 1)
        items, next_cursor, has_more = build_cursor_page(
            rows,
            limit,
            key=lambda message: (message.created_at, message.id),
            window_start=window_start,
            older_exists=lambda ts: self._repository.has_history_before(conversation_id, ts),
        )
        return list(reversed(items)), next_cursor, has_more

    def recent(self, conversation_id: int, limit: int) -> list[Message]:
        """Últimos mensajes de la conversación en orden cronológico (contexto del agente)."""
        return self._repository.recent(conversation_id, limit)

    def count_outbound_since(self, conversation_id: int, sender_type: str, since: datetime) -> int:
        return self._repository.count_outbound_since(conversation_id, sender_type, since)

    def find_by_external_id(self, external_message_id: str) -> Message | None:
        return self._repository.find_by_external_id(external_message_id)

    def get(self, conversation_id: int, message_id: int) -> Message:
        self._conversations.get(conversation_id)
        message = self._repository.get(conversation_id, message_id)
        if message is None:
            raise MessageNotFoundError()
        return message

    def create_outbound(
        self,
        conversation_id: int,
        content: str,
        sender_type: str,
        message_type: str = MESSAGE_TYPE_TEXT,
        media: MediaInfo | None = None,
    ) -> Message:
        """Mensaje saliente: queda en cola (`queued`); `sent_at` se fija cuando el proveedor lo acepta."""
        conversation = self._conversations.get(conversation_id)
        now = utcnow()
        message = Message(
            conversation_id=conversation_id,
            direction=DIRECTION_OUTBOUND,
            sender_type=sender_type,
            content=content,
            message_type=message_type,
            delivery_status=DELIVERY_QUEUED,
            created_at=now,
        )
        self._repository.add(message)
        if media is not None:
            self.attach_media(message, media)
        self._conversations.touch_activity(conversation, now, inbound=False)
        self._session.commit()
        logger.info(
            "Outbound message queued",
            extra={"event": "message.queued", "conversation_id": conversation_id, "message_id": message.id},
        )
        return message

    def record_inbound(
        self,
        conversation_id: int,
        content: str,
        external_message_id: str | None = None,
        received_at: datetime | None = None,
        message_type: str = MESSAGE_TYPE_TEXT,
        media: MediaInfo | None = None,
    ) -> tuple[Message, bool]:
        """Persiste un mensaje entrante del webhook. Debe llamarse **antes** de invocar IA o reglas.

        Es idempotente por `external_message_id` (el `wamid` es único globalmente): reprocesar el mismo
        evento devuelve el mensaje existente sin duplicarlo, también ante entregas simultáneas, porque
        el índice único parcial rechaza la segunda inserción.
        """
        conversation = self._conversations.get(conversation_id)
        if external_message_id is not None:
            existing = self._repository.find_by_external_id(external_message_id)
            if existing is not None:
                return existing, False

        now = utcnow()
        sent_at = received_at or now
        message = Message(
            conversation_id=conversation_id,
            direction=DIRECTION_INBOUND,
            sender_type=SENDER_PERSON,
            content=content,
            message_type=message_type,
            sent_at=sent_at,
            delivery_status=DELIVERY_RECEIVED,
            external_message_id=external_message_id,
            created_at=now,
        )
        try:
            self._repository.add(message)
            if media is not None:
                self.attach_media(message, media)
            self._conversations.touch_activity(conversation, sent_at, inbound=True)
            self._session.commit()
        except IntegrityError:
            self._session.rollback()
            existing = (
                self._repository.find_by_external_id(external_message_id) if external_message_id else None
            )
            if existing is None:
                raise
            return existing, False
        logger.info(
            "Inbound message stored",
            extra={"event": "message.received", "conversation_id": conversation_id, "message_id": message.id},
        )
        return message, True

    def attach_media(self, message: Message, info: MediaInfo) -> MessageMedia:
        """Agrega el adjunto al mensaje (sin confirmar la transacción)."""
        media = MessageMedia(
            message_id=message.id,
            external_media_id=info.external_media_id,
            storage_key=info.storage_key,
            mime_type=info.mime_type,
            file_name=info.file_name,
            file_size_bytes=info.file_size_bytes,
        )
        self._media.add(media)
        message.media = media
        return media

    def update_media(self, media: MessageMedia, storage_key: str | None, file_size_bytes: int | None) -> None:
        media.storage_key = storage_key
        media.file_size_bytes = file_size_bytes
        self._media.add(media)
        self._session.commit()

    def mark_accepted(self, message: Message, external_message_id: str) -> Message:
        """El proveedor aceptó el mensaje: guarda su `wamid` y lo pasa a `sent` (aceptación ≠ entrega)."""
        message.external_message_id = external_message_id
        return self._advance(message, DELIVERY_SENT, utcnow())

    def mark_failed(self, message: Message) -> Message:
        return self._advance(message, DELIVERY_FAILED, None)

    def apply_provider_status(
        self, external_message_id: str, target: str, occurred_at: datetime | None
    ) -> Message | None:
        """Evento de estado del proveedor, identificado por `wamid`. Devuelve `None` si el mensaje no existe."""
        message = self._repository.find_by_external_id(external_message_id)
        if message is None or message.direction == DIRECTION_INBOUND:
            return None
        return self._advance(message, target, occurred_at)

    def update_delivery_status(
        self, message_id: int, target: str, occurred_at: datetime | None
    ) -> Message:
        message = self._repository.get_by_id(message_id)
        if message is None:
            raise MessageNotFoundError()
        if message.direction == DIRECTION_INBOUND:
            raise MessageDeliveryNotApplicableError()
        return self._advance(message, target, occurred_at)

    def _advance(self, message: Message, target: str, occurred_at: datetime | None) -> Message:
        new_status = next_delivery_status(message.delivery_status, target)
        if new_status == message.delivery_status:
            if self._session.is_modified(message):  # p. ej. se guardó el wamid sin cambiar de estado
                self._session.commit()
            return message  # evento duplicado, atrasado o posterior a un estado final
        message.delivery_status = new_status
        if new_status != DELIVERY_FAILED and message.sent_at is None:
            message.sent_at = occurred_at or datetime.now(timezone.utc)
        self._repository.add(message)
        self._session.commit()
        logger.info(
            "Message delivery status changed",
            extra={"event": "message.delivery_status_changed", "message_id": message.id, "delivery_status": new_status},
        )
        return message

    def has_inbound_after(self, conversation_id: int, message_id: int) -> bool:
        return self._repository.has_inbound_after(conversation_id, message_id)
