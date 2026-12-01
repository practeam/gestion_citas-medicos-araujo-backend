import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.conversations.conversation_constants import (
    HANDLER_AI,
    HANDLER_STAFF,
    HANDLERS,
    HANDOFF_REASONS,
    RECENT_WINDOW,
    SERVICE_WINDOW,
    STATUS_CLOSED,
    STATUS_OPEN,
)
from app.modules.conversations.conversation_exceptions import (
    ConversationAlreadyOpenError,
    ConversationClosedError,
    ConversationNotFoundError,
    ConversationPersonNotFoundError,
)
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.repositories.conversation_repository import ConversationRepository
from app.modules.conversations.repositories.message_repository import MessageRepository
from app.modules.persons.models.person_model import Person
from app.modules.persons.person_exceptions import PersonNotFoundError
from app.modules.persons.services.person_service import PersonService
from app.shared.pagination.cursor import build_cursor_page, decode_cursor
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)

DEFAULT_CONTACT_FIRST_NAME = "Contacto"
CONTACT_LAST_NAME = "WhatsApp"


@dataclass(frozen=True)
class InboxEntry:
    conversation: Conversation
    person: Person
    assigned_staff_member_id: int | None
    last_message: Message | None


def phone_digits(phone: str | None) -> str | None:
    """Teléfono normalizado como `wa_id` (solo dígitos, 6–15); `None` si no parece un número."""
    digits = "".join(character for character in phone or "" if character.isdigit())
    return digits if 6 <= len(digits) <= 15 else None


def whatsapp_number(person: Person) -> str | None:
    """Número de WhatsApp de la persona: `phone_whatsapp` y, si no lo tiene, `phone` (datos anteriores)."""
    return person.phone_whatsapp or person.phone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ConversationService:
    """La conversación pertenece a `person` (no a `patient`): puede ser de alguien aún no registrado."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = ConversationRepository(session)
        self._messages = MessageRepository(session)
        self._persons = PersonService(session)

    def create(self, person_id: int, channel: str) -> Conversation:
        person = self._ensure_person(person_id)
        now = utcnow()
        conversation = Conversation(
            person_id=person_id,
            channel=channel,
            status=STATUS_OPEN,
            handler=HANDLER_STAFF,  # las conversaciones creadas por el personal son manuales (spec 29 §5.2)
            # Si la persona tiene número de WhatsApp, la respuesta del contacto reutiliza esta conversación.
            external_contact_id=phone_digits(whatsapp_number(person)),
            last_message_at=now,
        )
        try:
            self._repository.add(conversation)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConversationAlreadyOpenError() from exc
        logger.info(
            "Conversation created",
            extra={"event": "conversation.created", "conversation_id": conversation.id},
        )
        return conversation

    def get_or_open(self, person_id: int, channel: str) -> tuple[Conversation, bool]:
        """Reutiliza la sesión abierta de la persona en el canal; solo crea una si no existe."""
        self._ensure_person(person_id)
        existing = self._repository.find_open(person_id, channel)
        if existing is not None:
            return existing, False
        return self.create(person_id, channel), True

    def get_or_open_for_contact(
        self,
        channel: str,
        contact_ids: Sequence[str],
        display_name: str | None,
        initial_handler: str = HANDLER_STAFF,
    ) -> tuple[Conversation, bool]:
        """Conversación abierta del contacto identificado por el proveedor (webhook), creándola si falta.

        `contact_ids` son los identificadores del contacto en orden de preferencia (`wa_id` y/o BSUID).
        El contacto no tiene por qué existir como paciente ni como persona: si no se reconoce, se crea
        una `person` mínima que el personal puede completar después. Es seguro ante entregas
        simultáneas: el índice único parcial evita una segunda conversación abierta.
        """
        existing = self._repository.find_open_by_contact(channel, contact_ids)
        if existing is not None:
            return existing, False

        person_id = self._resolve_person(channel, contact_ids, display_name)
        conversation = Conversation(
            person_id=person_id,
            channel=channel,
            status=STATUS_OPEN,
            handler=initial_handler,
            external_contact_id=contact_ids[0],
            last_message_at=utcnow(),
        )
        try:
            self._repository.add(conversation)
            self._session.commit()
        except IntegrityError:
            self._session.rollback()
            concurrent = self._repository.find_open_by_contact(channel, contact_ids)
            if concurrent is None:
                raise
            return concurrent, False
        logger.info(
            "Conversation opened for contact",
            extra={"event": "conversation.opened_for_contact", "conversation_id": conversation.id},
        )
        return conversation, True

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

    def inbox(
        self,
        status: str | None,
        channel: str | None,
        assigned_staff_member_id: int | None,
        unassigned: bool,
        limit: int,
        cursor: str | None,
        handler: str | None = None,
        handoff_pending: bool = False,
    ) -> tuple[list[InboxEntry], str | None, bool]:
        """Bandeja de atención por actividad reciente, paginada por cursor.

        La primera página muestra las conversaciones con actividad en las últimas 24 horas; con
        `next_cursor` el cliente retrocede en el historial sin límite inferior.
        """
        before = decode_cursor(cursor) if cursor else None
        window_start = None if before else utcnow() - RECENT_WINDOW
        rows = self._repository.inbox(
            status, channel, assigned_staff_member_id, unassigned, window_start, before, limit + 1,
            handler, handoff_pending,
        )  # fmt: skip
        rows, next_cursor, has_more = build_cursor_page(
            rows,
            limit,
            key=lambda row: (row[0].last_message_at, row[0].id),
            window_start=window_start,
            older_exists=lambda ts: self._repository.has_inbox_activity_before(ts, status, channel),
        )
        last_messages = self._messages.get_many([row[3] for row in rows if row[3] is not None])
        entries = [InboxEntry(row[0], row[1], row[2], last_messages.get(row[3])) for row in rows]
        return entries, next_cursor, has_more

    @staticmethod
    def reply_window_expires_at(conversation: Conversation, now: datetime | None = None) -> datetime | None:
        """Fin de la ventana de atención de 24 h (desde el último mensaje del contacto), si sigue abierta."""
        if conversation.last_inbound_at is None:
            return None
        expires_at = conversation.last_inbound_at + SERVICE_WINDOW
        return expires_at if expires_at > (now or utcnow()) else None

    def set_status(self, conversation_id: int, status: str) -> Conversation:
        """Cerrar fija `closed_at` y termina la asignación activa; reabrir limpia `closed_at` (explícito).

        Los mensajes y el historial de asignaciones no se tocan. Repetir el mismo estado no cambia nada.
        """
        conversation = self.get(conversation_id)
        if conversation.status == status:
            return conversation
        if status == STATUS_CLOSED:
            now = utcnow()
            conversation.status = STATUS_CLOSED
            conversation.closed_at = now
            self._repository.end_active_assignment(conversation.id, now)
        else:
            conversation.status = STATUS_OPEN
            conversation.closed_at = None
        try:
            self._repository.add(conversation)
            self._session.commit()
        except IntegrityError as exc:  # reabrir con otra conversación abierta del mismo contacto
            self._session.rollback()
            raise ConversationAlreadyOpenError() from exc
        logger.info(
            "Conversation status changed",
            extra={"event": "conversation.status_changed", "conversation_id": conversation.id, "status": status},
        )
        return conversation

    def relink_person(self, conversation_id: int, person_id: int) -> Conversation:
        """Pasa la conversación a la persona real del contacto (spec 30 §8), p. ej. tras verificarlo por su número."""
        conversation = self.get(conversation_id)
        if conversation.person_id == person_id:
            return conversation
        self._ensure_person(person_id)
        conversation.person_id = person_id
        self._repository.add(conversation)
        self._session.commit()
        logger.info(
            "Conversation relinked to person",
            extra={"event": "conversation.person_relinked", "conversation_id": conversation.id},
        )
        return conversation

    # --- responsable (spec 29) --------------------------------------------------------------------

    def set_handler(self, conversation_id: int, handler: str) -> Conversation:
        """Cambia el responsable. `staff` pausa la IA; `ai` termina la asignación activa y limpia la derivación.

        Una conversación cerrada no puede cambiar de responsable. Repetir el valor actual no cambia nada.
        """
        if handler not in HANDLERS:
            raise ValueError(handler)
        conversation = self.get(conversation_id)
        if conversation.status == STATUS_CLOSED:
            raise ConversationClosedError()
        if conversation.handler == handler and conversation.handoff_requested_at is None:
            return conversation
        if handler == HANDLER_AI:
            self._repository.end_active_assignment(conversation.id, utcnow())
        conversation.handler = handler
        conversation.handoff_requested_at = None
        conversation.handoff_reason = None
        self._repository.add(conversation)
        self._session.commit()
        logger.info(
            "Conversation handler changed",
            extra={"event": "conversation.handler_changed", "conversation_id": conversation.id, "handler": handler},
        )
        return conversation

    def request_handoff(self, conversation: Conversation, reason: str) -> Conversation:
        """La IA pide ayuda humana: queda en `staff`, sin asignación y marcada como pendiente de atención."""
        conversation.handler = HANDLER_STAFF
        conversation.handoff_requested_at = utcnow()
        conversation.handoff_reason = reason if reason in HANDOFF_REASONS else "other"
        self._repository.add(conversation)
        self._session.commit()
        logger.info(
            "Conversation handoff requested",
            extra={
                "event": "agent.handoff",
                "conversation_id": conversation.id,
                "handoff_reason": conversation.handoff_reason,
            },
        )
        return conversation

    def take_over_by_staff(self, conversation: Conversation) -> None:
        """El personal atiende: la IA se pausa y la derivación pendiente (si la hay) se da por atendida.

        No confirma la transacción si no hay nada que cambiar; si cambia algo, la confirma.
        """
        if conversation.handler == HANDLER_STAFF and conversation.handoff_requested_at is None:
            return
        conversation.handler = HANDLER_STAFF
        conversation.handoff_requested_at = None
        conversation.handoff_reason = None
        self._repository.add(conversation)
        self._session.commit()

    def touch_activity(self, conversation: Conversation, at: datetime, inbound: bool) -> None:
        """Avanza `last_message_at` (y `last_inbound_at` si lo envió el contacto); nunca retrocede.

        No confirma la transacción: lo hace quien registra el mensaje, en la misma operación.
        """
        if conversation.last_message_at is None or at > conversation.last_message_at:
            conversation.last_message_at = at
        if inbound and (conversation.last_inbound_at is None or at > conversation.last_inbound_at):
            conversation.last_inbound_at = at

    def _ensure_person(self, person_id: int) -> Person:
        try:
            return self._persons.get(person_id)
        except PersonNotFoundError as exc:
            raise ConversationPersonNotFoundError() from exc

    def _resolve_person(self, channel: str, contact_ids: Sequence[str], display_name: str | None) -> int:
        """Persona del contacto: la de su última conversación, una con el mismo teléfono o una nueva."""
        previous = self._repository.find_latest_by_contact(channel, contact_ids)
        if previous is not None:
            return previous.person_id

        phone_id = next((value for value in contact_ids if phone_digits(value) == value), None)
        if phone_id is not None:
            known = self._persons.find_by_phone([phone_id, f"+{phone_id}"])
            if known is not None:
                return known.id

        name = (display_name or "").strip()[:100] or DEFAULT_CONTACT_FIRST_NAME
        person = self._persons.create(
            {
                "first_name": name,
                "last_name": CONTACT_LAST_NAME,
                # El contacto solo aporta su número de WhatsApp; `phone` (llamadas) queda vacío.
                "phone_whatsapp": f"+{phone_id}" if phone_id else None,
            }
        )
        return person.id
