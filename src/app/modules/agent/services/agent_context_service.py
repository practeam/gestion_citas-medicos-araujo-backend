"""Estado del agente por conversación (spec 30 §8). Lo escriben solo las herramientas, nunca el modelo."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.agent.agent_constants import IDENTITY_UNIDENTIFIED
from app.modules.agent.models.conversation_agent_context_model import ConversationAgentContext


class AgentContextService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, conversation_id: int) -> ConversationAgentContext:
        """El contexto de la conversación; lo crea (`unidentified`) la primera vez."""
        context = self._find(conversation_id)
        if context is not None:
            return context
        context = ConversationAgentContext(
            conversation_id=conversation_id, identity_status=IDENTITY_UNIDENTIFIED,
            verification_attempts=0, verification_locked=False, bookings_today=0,
        )  # fmt: skip
        try:
            self._session.add(context)
            self._session.commit()
        except IntegrityError:  # otra llamada lo creó a la vez
            self._session.rollback()
            context = self._find(conversation_id)
            if context is None:
                raise
        return context

    def save(self, context: ConversationAgentContext) -> None:
        self._session.add(context)
        self._session.commit()

    def change_marker(self, conversation_id: int) -> tuple:
        """Huella de lo agendado, cancelado o reprogramado: si cambia durante un turno, el turno tuvo efectos.

        Lee columnas (no la entidad) para ver lo que confirmaron las herramientas en sus propias sesiones.
        """
        row = self._session.execute(
            select(
                ConversationAgentContext.bookings_day, ConversationAgentContext.bookings_today,
                ConversationAgentContext.changes_day, ConversationAgentContext.changes_today,
            ).where(ConversationAgentContext.conversation_id == conversation_id)
        ).first()  # fmt: skip
        return tuple(row) if row else (None, 0, None, 0)

    def _find(self, conversation_id: int) -> ConversationAgentContext | None:
        return self._session.scalars(
            select(ConversationAgentContext).where(ConversationAgentContext.conversation_id == conversation_id)
        ).first()
