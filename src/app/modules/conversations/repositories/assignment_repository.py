from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.conversations.models.conversation_assignment_model import ConversationAssignment
from app.modules.conversations.models.conversation_model import Conversation


class AssignmentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, assignment_id: int) -> ConversationAssignment | None:
        return self._session.get(ConversationAssignment, assignment_id)

    def get_active(self, conversation_id: int) -> ConversationAssignment | None:
        return self._session.scalars(
            select(ConversationAssignment).where(
                ConversationAssignment.conversation_id == conversation_id,
                ConversationAssignment.ended_at.is_(None),
            )
        ).first()

    def add(self, assignment: ConversationAssignment) -> None:
        self._session.add(assignment)
        self._session.flush()

    def flush(self) -> None:
        self._session.flush()

    def list_for_conversation(self, conversation_id: int) -> list[ConversationAssignment]:
        statement = (
            select(ConversationAssignment)
            .where(ConversationAssignment.conversation_id == conversation_id)
            .order_by(ConversationAssignment.assigned_at, ConversationAssignment.id)
        )
        return list(self._session.scalars(statement).all())

    def list_assigned_to(
        self, staff_member_id: int, status: str | None, channel: str | None, offset: int, limit: int
    ) -> tuple[list[tuple[Conversation, ConversationAssignment]], int]:
        """Conversaciones cuya asignación **activa** corresponde al miembro del personal."""
        statement = (
            select(Conversation, ConversationAssignment)
            .join(ConversationAssignment, ConversationAssignment.conversation_id == Conversation.id)
            .where(
                ConversationAssignment.staff_member_id == staff_member_id,
                ConversationAssignment.ended_at.is_(None),
            )
        )
        if status is not None:
            statement = statement.where(Conversation.status == status)
        if channel is not None:
            statement = statement.where(Conversation.channel == channel)

        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self._session.execute(
            statement.order_by(ConversationAssignment.assigned_at.desc(), Conversation.id)
            .offset(offset)
            .limit(limit)
        ).all()
        return [(row[0], row[1]) for row in rows], total
