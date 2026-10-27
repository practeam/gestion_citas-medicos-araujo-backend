from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.conversations.conversation_constants import STATUS_OPEN
from app.modules.conversations.models.conversation_assignment_model import ConversationAssignment
from app.modules.conversations.models.conversation_model import Conversation
from app.shared.pagination.page import SortOrder

SORTABLE = {"id": Conversation.id, "started_at": Conversation.started_at}


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, conversation_id: int) -> Conversation | None:
        return self._session.get(Conversation, conversation_id)

    def add(self, conversation: Conversation) -> None:
        self._session.add(conversation)
        self._session.flush()

    def find_open(self, person_id: int, channel: str) -> Conversation | None:
        statement = (
            select(Conversation)
            .where(
                Conversation.person_id == person_id,
                Conversation.channel == channel,
                Conversation.status == STATUS_OPEN,
            )
            .order_by(Conversation.id.desc())
        )
        return self._session.scalars(statement).first()

    def end_active_assignment(self, conversation_id: int, ended_at: datetime) -> None:
        """Termina la asignación activa (si existe) en la misma transacción que cierra la conversación."""
        self._session.execute(
            update(ConversationAssignment)
            .where(
                ConversationAssignment.conversation_id == conversation_id,
                ConversationAssignment.ended_at.is_(None),
            )
            .values(ended_at=ended_at)
        )

    def list(
        self,
        person_id: int | None,
        channel: str | None,
        status: str | None,
        started_from: datetime | None,
        started_to: datetime | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[Conversation], int]:
        statement = select(Conversation)
        if person_id is not None:
            statement = statement.where(Conversation.person_id == person_id)
        if channel is not None:
            statement = statement.where(Conversation.channel == channel)
        if status is not None:
            statement = statement.where(Conversation.status == status)
        if started_from is not None:
            statement = statement.where(Conversation.started_at >= started_from)
        if started_to is not None:
            statement = statement.where(Conversation.started_at < started_to)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(direction, Conversation.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
