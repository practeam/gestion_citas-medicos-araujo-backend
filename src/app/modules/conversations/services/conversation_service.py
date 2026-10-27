import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.modules.conversations.conversation_constants import STATUS_CLOSED, STATUS_OPEN
from app.modules.conversations.conversation_exceptions import (
    ConversationNotFoundError,
    ConversationPersonNotFoundError,
)
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.repositories.conversation_repository import ConversationRepository
from app.modules.persons.person_exceptions import PersonNotFoundError
from app.modules.persons.services.person_service import PersonService
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class ConversationService:
    """La conversación pertenece a `person` (no a `patient`): puede ser de alguien aún no registrado."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = ConversationRepository(session)
        self._persons = PersonService(session)

    def create(self, person_id: int, channel: str) -> Conversation:
        self._ensure_person(person_id)
        conversation = Conversation(person_id=person_id, channel=channel, status=STATUS_OPEN)
        self._repository.add(conversation)
        self._session.commit()
        logger.info(
            "Conversation created",
            extra={"event": "conversation.created", "conversation_id": conversation.id},
        )
        return conversation

    def get_or_open(self, person_id: int, channel: str) -> tuple[Conversation, bool]:
        """Reutiliza la sesión abierta de la persona en el canal; solo crea una si no existe.

        Pensado para el webhook (procesar el mismo evento varias veces no crea conversaciones).
        """
        self._ensure_person(person_id)
        existing = self._repository.find_open(person_id, channel)
        if existing is not None:
            return existing, False
        return self.create(person_id, channel), True

    def get(self, conversation_id: int) -> Conversation:
        conversation = self._repository.get(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError()
        return conversation

    def list(
        self,
        person_id: int | None,
        channel: str | None,
        status: str | None,
        started_from: datetime | None,
        started_to: datetime | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Conversation], int]:
        return self._repository.list(
            person_id, channel, status, started_from, started_to, sort_by, order,
            (page - 1) * page_size, page_size,
        )  # fmt: skip

    def list_for_person(self, person_id: int, **filters: Any) -> tuple[list[Conversation], int]:
        self._persons.get(person_id)  # 404 si la persona no existe
        return self.list(person_id=person_id, **filters)

    def set_status(self, conversation_id: int, status: str) -> Conversation:
        """Cerrar fija `closed_at` y termina la asignación activa; reabrir limpia `closed_at` (explícito).

        Los mensajes y el historial de asignaciones no se tocan. Repetir el mismo estado no cambia nada.
        """
        conversation = self.get(conversation_id)
        if conversation.status == status:
            return conversation
        if status == STATUS_CLOSED:
            now = datetime.now(timezone.utc)
            conversation.status = STATUS_CLOSED
            conversation.closed_at = now
            self._repository.end_active_assignment(conversation.id, now)
        else:
            conversation.status = STATUS_OPEN
            conversation.closed_at = None
        self._repository.add(conversation)
        self._session.commit()
        logger.info(
            "Conversation status changed",
            extra={"event": "conversation.status_changed", "conversation_id": conversation.id, "status": status},
        )
        return conversation

    def _ensure_person(self, person_id: int) -> None:
        try:
            self._persons.get(person_id)
        except PersonNotFoundError as exc:
            raise ConversationPersonNotFoundError() from exc
