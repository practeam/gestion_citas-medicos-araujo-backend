import logging
from datetime import datetime, timezone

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
    SENDER_PERSON,
)
from app.modules.conversations.conversation_exceptions import (
    MessageDeliveryNotApplicableError,
    MessageNotFoundError,
)
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.repositories.message_repository import MessageRepository
from app.modules.conversations.services.conversation_service import ConversationService
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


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

    def get(self, conversation_id: int, message_id: int) -> Message:
        self._conversations.get(conversation_id)
        message = self._repository.get(conversation_id, message_id)
        if message is None:
            raise MessageNotFoundError()
        return message

    def create_outbound(self, conversation_id: int, content: str, sender_type: str) -> Message:
        """Mensaje saliente interno: queda en cola; `sent_at` se fija al confirmarse el envío."""
        self._conversations.get(conversation_id)
        message = Message(
            conversation_id=conversation_id,
            direction=DIRECTION_OUTBOUND,
            sender_type=sender_type,
            content=content,
            message_type=MESSAGE_TYPE_TEXT,
            delivery_status=DELIVERY_QUEUED,
        )
        self._repository.add(message)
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
    ) -> tuple[Message, bool]:
        """Persiste un mensaje entrante (para el webhook, que aún no está implementado).

        Es idempotente por (`conversation_id`, `external_message_id`): reprocesar el mismo evento
        devuelve el mensaje existente sin duplicarlo. Debe llamarse **antes** de invocar IA o reglas.
        """
        self._conversations.get(conversation_id)
        if external_message_id is not None:
            existing = self._repository.find_by_external_id(conversation_id, external_message_id)
            if existing is not None:
                return existing, False
        message = Message(
            conversation_id=conversation_id,
            direction=DIRECTION_INBOUND,
            sender_type=SENDER_PERSON,
            content=content,
            message_type=MESSAGE_TYPE_TEXT,
            sent_at=received_at or datetime.now(timezone.utc),
            delivery_status=DELIVERY_RECEIVED,
            external_message_id=external_message_id,
        )
        self._repository.add(message)
        self._session.commit()
        logger.info(
            "Inbound message stored",
            extra={"event": "message.received", "conversation_id": conversation_id, "message_id": message.id},
        )
        return message, True

    def update_delivery_status(
        self, message_id: int, target: str, occurred_at: datetime | None
    ) -> Message:
        message = self._repository.get_by_id(message_id)
        if message is None:
            raise MessageNotFoundError()
        if message.direction == DIRECTION_INBOUND:
            raise MessageDeliveryNotApplicableError()

        new_status = next_delivery_status(message.delivery_status, target)
        if new_status == message.delivery_status:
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
