from datetime import datetime

from sqlalchemy import and_, exists, func, or_, select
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

    def find_by_external_id(self, external_message_id: str) -> Message | None:
        """El `wamid` es único globalmente (índice único parcial): no depende de la conversación."""
        return self._session.scalars(
            select(Message).where(Message.external_message_id == external_message_id)
        ).first()

    def recent(self, conversation_id: int, limit: int) -> list[Message]:
        """Los últimos `limit` mensajes de la conversación, en orden cronológico."""
        rows = self._session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        ).all()
        return list(reversed(rows))

    def count_outbound_since(self, conversation_id: int, sender_type: str, since: datetime) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(Message)
                .where(
                    Message.conversation_id == conversation_id,
                    Message.direction == "outbound",
                    Message.sender_type == sender_type,
                    Message.created_at >= since,
                )
            )
            or 0
        )

    def add(self, message: Message) -> None:
        self._session.add(message)
        self._session.flush()

    def get_many(self, message_ids: list[int]) -> dict[int, Message]:
        if not message_ids:
            return {}
        rows = self._session.scalars(select(Message).where(Message.id.in_(message_ids))).all()
        return {message.id: message for message in rows}

    def history(
        self,
        conversation_id: int,
        before: tuple[datetime, int] | None,
        window_start: datetime | None,
        limit: int,
    ) -> list[Message]:
        """Mensajes de más reciente a más antiguo con cursor `(created_at, id)`: `limit` filas.

        Sin cursor se acota a la ventana reciente (`created_at >= window_start`); con cursor continúa
        hacia atrás sin límite inferior. Usa `ix_message_conversation_id_created_at_id`.
        """
        statement = select(Message).where(Message.conversation_id == conversation_id)
        if before is not None:
            ts, item_id = before
            statement = statement.where(
                or_(Message.created_at < ts, and_(Message.created_at == ts, Message.id < item_id))
            )
        elif window_start is not None:
            statement = statement.where(Message.created_at >= window_start)
        return list(
            self._session.scalars(
                statement.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)
            ).all()
        )

    def has_history_before(self, conversation_id: int, ts: datetime) -> bool:
        statement = select(Message.id).where(Message.conversation_id == conversation_id, Message.created_at < ts)
        return self._session.scalar(select(exists(statement))) or False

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

    def has_inbound_after(self, conversation_id: int, message_id: int) -> bool:
        return (
            self._session.scalar(
                select(
                    exists().where(
                        Message.conversation_id == conversation_id,
                        Message.direction == "inbound",
                        Message.id > message_id,
                    )
                )
            )
            or False
        )
