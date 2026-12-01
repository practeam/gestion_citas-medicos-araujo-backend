from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import and_, exists, func, or_, select, update
from sqlalchemy.orm import Session

from app.modules.conversations.conversation_constants import STATUS_OPEN
from app.modules.conversations.models.conversation_assignment_model import ConversationAssignment
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.models.message_model import Message
from app.modules.persons.models.person_model import Person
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

    def find_open_by_contact(self, channel: str, contact_ids: Sequence[str]) -> Conversation | None:
        """Conversación abierta del contacto; respaldada por el índice único parcial `uq_conversation_open_contact`."""
        return self._session.scalars(
            select(Conversation)
            .where(
                Conversation.channel == channel,
                Conversation.status == STATUS_OPEN,
                Conversation.external_contact_id.in_(contact_ids),
            )
            .order_by(Conversation.id.desc())
        ).first()

    def find_latest_by_contact(self, channel: str, contact_ids: Sequence[str]) -> Conversation | None:
        """Última conversación (abierta o cerrada) del contacto: sirve para recuperar su `person`."""
        return self._session.scalars(
            select(Conversation)
            .where(Conversation.channel == channel, Conversation.external_contact_id.in_(contact_ids))
            .order_by(Conversation.id.desc())
        ).first()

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

    def inbox(
        self,
        status: str | None,
        channel: str | None,
        assigned_staff_member_id: int | None,
        unassigned: bool,
        window_start: datetime | None,
        before: tuple[datetime, int] | None,
        limit: int,
        handler: str | None = None,
        handoff_pending: bool = False,
    ) -> list[tuple[Conversation, Person, int | None, int | None]]:
        """Bandeja ordenada por actividad reciente (cursor `(last_message_at, id)`), `limit` filas.

        Devuelve (conversación, persona, trabajador asignado, id del último mensaje). El último mensaje
        se resuelve con una subconsulta correlacionada que usa el índice de `message`.
        """
        last_message_id = (
            select(Message.id)
            .where(Message.conversation_id == Conversation.id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(1)
            .correlate(Conversation)
            .scalar_subquery()
        )
        statement = (
            select(Conversation, Person, ConversationAssignment.staff_member_id, last_message_id)
            .join(Person, Person.id == Conversation.person_id)
            .outerjoin(
                ConversationAssignment,
                and_(
                    ConversationAssignment.conversation_id == Conversation.id,
                    ConversationAssignment.ended_at.is_(None),
                ),
            )
            .where(Conversation.last_message_at.is_not(None))
        )
        if status is not None:
            statement = statement.where(Conversation.status == status)
        if channel is not None:
            statement = statement.where(Conversation.channel == channel)
        if assigned_staff_member_id is not None:
            statement = statement.where(ConversationAssignment.staff_member_id == assigned_staff_member_id)
        if unassigned:
            statement = statement.where(ConversationAssignment.id.is_(None))
        if handler is not None:
            statement = statement.where(Conversation.handler == handler)
        if handoff_pending:
            statement = statement.where(Conversation.handoff_requested_at.is_not(None))
        if before is not None:
            ts, item_id = before
            statement = statement.where(
                or_(
                    Conversation.last_message_at < ts,
                    and_(Conversation.last_message_at == ts, Conversation.id < item_id),
                )
            )
        elif window_start is not None:
            statement = statement.where(Conversation.last_message_at >= window_start)

        rows = self._session.execute(
            statement.order_by(Conversation.last_message_at.desc(), Conversation.id.desc()).limit(limit)
        ).all()
        return [(row[0], row[1], row[2], row[3]) for row in rows]

    def has_inbox_activity_before(self, ts: datetime, status: str | None, channel: str | None) -> bool:
        statement = select(Conversation.id).where(Conversation.last_message_at < ts)
        if status is not None:
            statement = statement.where(Conversation.status == status)
        if channel is not None:
            statement = statement.where(Conversation.channel == channel)
        return self._session.scalar(select(exists(statement))) or False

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

    def has_active_assignment(self, conversation_id: int) -> bool:
        return (
            self._session.scalar(
                select(
                    exists().where(
                        ConversationAssignment.conversation_id == conversation_id,
                        ConversationAssignment.ended_at.is_(None),
                    )
                )
            )
            or False
        )
