import logging
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.conversations.conversation_constants import (
    DELIVERY_READ,
    HANDLER_AI,
    HANDLER_STAFF,
    MEDIA_MESSAGE_TYPES,
    MESSAGE_TYPE_TEXT,
    MESSAGE_TYPE_UNSUPPORTED,
)
from app.modules.conversations.services.conversation_service import ConversationService
from app.modules.conversations.services.message_service import MediaInfo, MessageService
from app.modules.reminders.services.reminder_service import ReminderService
from app.modules.whatsapp.schemas.whatsapp_schemas import (
    WebhookContact,
    WebhookMedia,
    WebhookMessage,
    WebhookPayload,
    WebhookResult,
    WebhookStatus,
    WebhookValue,
)
from app.modules.whatsapp.services.media_service import MediaService
from app.modules.whatsapp.services.outbound_service import clean_file_name
from app.modules.whatsapp.whatsapp_constants import (
    CHANNEL_WHATSAPP,
    MEDIA_RULES,
    base_mime,
)
from app.modules.whatsapp.whatsapp_exceptions import WebhookProcessingError

logger = logging.getLogger(__name__)

# Estados que Meta informa para mensajes salientes; `played` (voz reproducida) equivale a leído.
STATUS_MAP = {"sent": "sent", "delivered": "delivered", "read": DELIVERY_READ, "played": DELIVERY_READ, "failed": "failed"}
UNSUPPORTED_PLACEHOLDER = "[Tipo de mensaje no soportado: {type}]"
MEDIA_REJECTED_PLACEHOLDER = "[Archivo no admitido]"


class InboundMessageListener(Protocol):
    """Puerto por el que otros módulos (el agente, spec 29) reciben los mensajes entrantes nuevos.

    El webhook no conoce al agente: solo notifica. Una implementación debe limitarse a encolar trabajo
    y nunca lanzar el procesamiento pesado dentro de la petición de Meta.
    """

    def on_inbound_message(self, conversation, message) -> None: ...


def _from_unix(value: str | None) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc) if value else None
    except (ValueError, OverflowError, OSError):
        return None


class WebhookService:
    """Procesa los eventos de Meta: mensajes entrantes y estados de los mensajes salientes.

    El procesamiento es idempotente (Meta reintenta entregas durante 7 días y puede repetir eventos):
    un mensaje ya registrado no se duplica y un estado repetido o atrasado no degrada el actual.
    """

    def __init__(
        self,
        session: Session,
        settings: Settings,
        media: MediaService,
        listener: InboundMessageListener | None = None,
    ) -> None:
        self._session = session
        self._listener = listener
        self._settings = settings
        self._conversations = ConversationService(session)
        self._messages = MessageService(session)
        self._reminders = ReminderService(session, time_zone=settings.app_timezone)
        self._media = media

    def process(self, payload: WebhookPayload) -> WebhookResult:
        counters = {"messages": 0, "duplicated": 0, "statuses": 0}
        failures = 0
        if payload.object != "whatsapp_business_account":
            logger.warning("Webhook with unexpected object", extra={"event": "whatsapp.unexpected_object"})
            return WebhookResult(messages_processed=0, messages_duplicated=0, statuses_processed=0)

        for entry in payload.entry:
            for change in entry.changes:
                if change.field != "messages":
                    logger.info(
                        "Webhook change ignored",
                        extra={"event": "whatsapp.change_ignored", "field": change.field, "reason": "field_not_handled"},
                    )
                    continue
                if not self._is_our_number(change.value):
                    continue
                contacts = self._index_contacts(change.value.contacts)
                for message in change.value.messages:
                    try:
                        created = self._process_message(message, contacts)
                        if created is not None:
                            counters["messages" if created else "duplicated"] += 1
                    except Exception:  # noqa: BLE001 - se aísla cada mensaje; el lote se reintenta al final
                        self._session.rollback()
                        failures += 1
                        logger.exception(
                            "Inbound message processing failed",
                            extra={"event": "whatsapp.message_failed", "external_message_id": message.id},
                        )
                for status in change.value.statuses:
                    try:
                        self._process_status(status)
                        counters["statuses"] += 1
                    except Exception:  # noqa: BLE001
                        self._session.rollback()
                        failures += 1
                        logger.exception(
                            "Status processing failed",
                            extra={"event": "whatsapp.status_failed", "external_message_id": status.id},
                        )
        logger.info(
            "Webhook processed",
            extra={
                "event": "whatsapp.webhook_processed",
                "messages_processed": counters["messages"],
                "messages_duplicated": counters["duplicated"],
                "statuses_processed": counters["statuses"],
                "failures": failures,
            },
        )
        if failures:
            # 500: Meta reintenta el lote; lo ya guardado no se duplica gracias a la idempotencia.
            raise WebhookProcessingError()
        return WebhookResult(
            messages_processed=counters["messages"],
            messages_duplicated=counters["duplicated"],
            statuses_processed=counters["statuses"],
        )

    # ------------------------------------------------------------------------------------------

    def _is_our_number(self, value: WebhookValue) -> bool:
        phone_number_id = value.metadata.phone_number_id if value.metadata else None
        if phone_number_id != self._settings.whatsapp_phone_number_id:
            logger.warning(
                "Webhook for another phone number ignored",
                extra={
                    "event": "whatsapp.foreign_number",
                    "received_phone_number_id": phone_number_id,  # identificador técnico de Meta, no un teléfono
                    "expected_phone_number_id": self._settings.whatsapp_phone_number_id or None,
                    "hint": "WHATSAPP_PHONE_NUMBER_ID debe ser el 'Phone number ID', no el número ni el WABA ID",
                },
            )
            return False
        return True

    @staticmethod
    def _index_contacts(contacts: list[WebhookContact]) -> dict[str, WebhookContact]:
        index: dict[str, WebhookContact] = {}
        for contact in contacts:
            for key in (contact.wa_id, contact.user_id):
                if key:
                    index[key] = contact
        return index

    def _process_message(self, message: WebhookMessage, contacts: dict[str, WebhookContact]) -> bool | None:
        """`True` si el mensaje era nuevo, `False` si ya estaba registrado, `None` si no se pudo atribuir."""
        logger.info(
            "Inbound message received",
            extra={"event": "whatsapp.message_received", "external_message_id": message.id, "message_type": message.type},
        )
        existing = self._messages.find_by_external_id(message.id)
        if existing is not None:
            # Reentrega de Meta: no se crea nada (ni siquiera una conversación), pero se reintenta un adjunto pendiente.
            self._retry_pending_media(existing)
            return False

        contact = contacts.get(message.sender or "") or contacts.get(message.from_user_id or "")
        # El identificador de WhatsApp (`wa_id`/número) es preferente; el BSUID cubre a quien oculta su número.
        wa_id = message.sender or (contact.wa_id if contact else None)
        bsuid = message.from_user_id or (contact.user_id if contact else None)
        contact_ids = [value for value in (wa_id, bsuid) if value]
        if not contact_ids:
            logger.warning("Inbound message without contact id", extra={"event": "whatsapp.no_contact"})
            return None

        display_name = contact.profile.name if contact and contact.profile else None
        conversation, _ = self._conversations.get_or_open_for_contact(
            CHANNEL_WHATSAPP, contact_ids, display_name, initial_handler=self._initial_handler()
        )

        content, message_type, media_info = self._content_of(message)
        stored, created = self._messages.record_inbound(
            conversation.id,
            content,
            external_message_id=message.id,
            received_at=_from_unix(message.timestamp),
            message_type=message_type,
            media=media_info,
        )
        self._retry_pending_media(stored)
        if created:
            self._notify(conversation, stored)
        return created

    def _initial_handler(self) -> str:
        """Responsable de una conversación nueva (spec 29 §5.2)."""
        if self._settings.agent_enabled and self._settings.agent_default_handler == HANDLER_AI:
            return HANDLER_AI
        return HANDLER_STAFF

    def _notify(self, conversation, message) -> None:
        """Avisa al agente; un fallo aquí nunca debe perder el mensaje ni hacer fallar el webhook."""
        if self._listener is None:
            return
        try:
            self._listener.on_inbound_message(conversation, message)
        except Exception:  # noqa: BLE001 - el worker recupera los mensajes sin respuesta (spec 29 §6.5)
            self._session.rollback()
            logger.exception(
                "Inbound listener failed",
                extra={"event": "agent.enqueue_failed", "conversation_id": conversation.id},
            )

    def _retry_pending_media(self, message) -> None:
        if message.media is not None and not message.media.is_stored:
            self._media.try_ingest_inbound(message)

    @staticmethod
    def _content_of(message: WebhookMessage) -> tuple[str, str, MediaInfo | None]:
        if message.type == MESSAGE_TYPE_TEXT and message.text is not None:
            return message.text.body, MESSAGE_TYPE_TEXT, None
        if message.type == "button" and message.button is not None and message.button.text.strip():
            return message.button.text, MESSAGE_TYPE_TEXT, None  # equivale a que el contacto lo escribiera
        if message.type in MEDIA_MESSAGE_TYPES:
            media: WebhookMedia | None = getattr(message, message.type)
            mime = base_mime(media.mime_type) if media else ""
            if media is None or not media.id or mime not in MEDIA_RULES[message.type][1]:
                return MEDIA_REJECTED_PLACEHOLDER, MESSAGE_TYPE_UNSUPPORTED, None
            return (
                (media.caption or "").strip(),
                message.type,
                MediaInfo(mime_type=mime, file_name=clean_file_name(media.filename), external_media_id=media.id),
            )
        return UNSUPPORTED_PLACEHOLDER.format(type=message.type[:30]), MESSAGE_TYPE_UNSUPPORTED, None

    def _process_status(self, status: WebhookStatus) -> None:
        target = STATUS_MAP.get(status.status)
        logger.info(
            "Delivery status received",
            extra={"event": "whatsapp.status_received", "external_message_id": status.id, "provider_status": status.status},
        )
        if target is None:
            return
        if target == "failed":
            # Solo código y título: el detalle puede incluir datos del contacto.
            error = status.errors[0] if status.errors else None
            logger.error(
                "WhatsApp reported a delivery failure",
                extra={
                    "event": "whatsapp.delivery_failed",
                    "external_message_id": status.id,
                    "error_code": error.code if error else None,
                    "error_title": error.title if error else None,
                },
            )
        message = self._messages.apply_provider_status(status.id, target, _from_unix(status.timestamp))
        if message is None and self._reminders.apply_delivery_status(status.id, status.status):
            return  # era el estado de un recordatorio de cita, que no genera mensajes en la bandeja
        if message is None:
            logger.info(
                "Status for an unknown message",
                extra={"event": "whatsapp.status_unknown_message", "external_message_id": status.id},
            )
