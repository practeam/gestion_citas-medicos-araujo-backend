from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.conversations.models.message_model import Message
from app.shared.pagination.page import SortOrder


class MessageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, conversation_id: int, message_id: int) -> Message | None:
        return self._session.scalars(
            select(Message).where(Message.id == message_id, Message.conversation_id == conversation_id)
        ).first()

    def get_by_id(self, message_id: int) -> Message | None:
        return self._session.get(Message, message_id)

    def find_by_external_id(self, conversation_id: int, external_message_id: str) -> Message | None:
        return self._session.scalars(
            select(Message).where(
                Message.conversation_id == conversation_id,
                Message.external_message_id == external_message_id,
            )
        ).first()

    def add(self, message: Message) -> None:
        self._session.add(message)
        self._session.flush()

    def list(
        self,
        conversation_id: int,
        direction: str | None,
        sender_type: str | None,
        delivery_status: str | None,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[Message], int]:
        statement = select(Message).where(Message.conversation_id == conversation_id)
        if direction is not None:
            statement = statement.where(Message.direction == direction)
        if sender_type is not None:
            statement = statement.where(Message.sender_type == sender_type)
        if delivery_status is not None:
            statement = statement.where(Message.delivery_status == delivery_status)

        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        ordering = (Message.id.desc(),) if order == "desc" else (Message.id.asc(),)
        items = self._session.scalars(statement.order_by(*ordering).offset(offset).limit(limit)).all()
        return list(items), total
