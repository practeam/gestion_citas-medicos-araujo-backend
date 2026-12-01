import logging
import os
import re
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.modules.conversations.conversation_constants import (
    MESSAGE_TYPE_TEMPLATE,
    MESSAGE_TYPE_TEXT,
    SENDER_STAFF,
)
from app.modules.conversations.conversation_exceptions import ConversationContactRequiredError
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.services.conversation_service import (
    ConversationService,
    phone_digits,
    whatsapp_number,
)
from app.modules.conversations.services.message_service import MediaInfo, MessageService
from app.modules.persons.services.person_service import PersonService
from app.modules.whatsapp.clients.whatsapp_client import Recipient, WhatsAppClient
from app.modules.whatsapp.services.media_service import build_storage_key
from app.modules.whatsapp.whatsapp_constants import (
    ERROR_REENGAGEMENT_WINDOW,
    MEDIA_RULES,
    base_mime,
    extension_for,
    kind_for_mime,
    matches_signature,
)
from app.modules.whatsapp.whatsapp_exceptions import (
    MediaValidationError,
    ReplyWindowClosedError,
    WhatsAppApiError,
)
from app.shared.storage.r2_storage import R2Storage

logger = logging.getLogger(__name__)

_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
MAX_FILE_NAME_LENGTH = 255


def clean_file_name(name: str | None) -> str | None:
    """Nombre para mostrar: solo el último componente, sin caracteres de control. No es una clave de almacenamiento."""
    if not name:
        return None
    base = os.path.basename(name.replace("\\", "/"))
    base = _CONTROL_CHARACTERS.sub("", base).strip()
    return base[:MAX_FILE_NAME_LENGTH] or None


class OutboundService:
    """Envío de mensajes del personal por WhatsApp: valida, registra en cola, envía y actualiza el estado.

    Flujo (spec 25 §5.3): validar → comprobar la ventana de 24 h → registrar `queued` → enviar a Meta →
    guardar el `wamid` y pasar a `sent` (o a `failed` sin perder la trazabilidad del mensaje).
    """

    def __init__(self, session: Session, client: WhatsAppClient, storage: R2Storage) -> None:
        self._client = client
        self._storage = storage
        self._conversations = ConversationService(session)
        self._messages = MessageService(session)
        self._persons = PersonService(session)

    def send_text(self, conversation_id: int, content: str, sender_type: str = SENDER_STAFF) -> Message:
        """Texto libre. `sender_type='ai'` lo usa el agente (spec 29); el resto de los envíos son del personal."""
        conversation, recipient = self._prepare(conversation_id, requires_window=True)
        message = self._messages.create_outbound(conversation.id, content, sender_type, MESSAGE_TYPE_TEXT)
        if sender_type == SENDER_STAFF:
            self._conversations.take_over_by_staff(conversation)
        return self._dispatch(message, lambda: self._client.send_text(recipient, content))

    def send_template(
        self, conversation_id: int, name: str, language_code: str, components: list[dict[str, Any]] | None
    ) -> Message:
        """Las plantillas aprobadas pueden enviarse fuera de la ventana de 24 h."""
        conversation, recipient = self._prepare(conversation_id, requires_window=False)
        message = self._messages.create_outbound(conversation.id, name, SENDER_STAFF, MESSAGE_TYPE_TEMPLATE)
        self._conversations.take_over_by_staff(conversation)
        return self._dispatch(
            message, lambda: self._client.send_template(recipient, name, language_code, components)
        )

    def send_media(
        self,
        conversation_id: int,
        content: bytes,
        content_type: str | None,
        file_name: str | None,
        caption: str | None,
    ) -> Message:
        kind, mime = self._validate_upload(content, content_type, file_name)
        conversation, recipient = self._prepare(conversation_id, requires_window=True)
        caption = (caption or "").strip()
        display_name = clean_file_name(file_name)
        message = self._messages.create_outbound(
            conversation.id,
            caption,
            SENDER_STAFF,
            kind,
            MediaInfo(mime_type=mime, file_name=display_name, file_size_bytes=len(content)),
        )
        self._conversations.take_over_by_staff(conversation)

        def deliver() -> str:
            key = build_storage_key(conversation.id, message.id, kind, mime)
            self._storage.upload(key, content, mime)
            self._messages.update_media(message.media, key, len(content))
            # La clave de R2 no sirve como identificador de WhatsApp: el archivo se sube a Meta aparte.
            upload_name = display_name or f"file{extension_for(kind, mime)}"
            media_id = self._client.upload_media(content, mime, upload_name)
            return self._client.send_media(recipient, kind, media_id, caption or None, display_name)

        return self._dispatch(message, deliver)

    # ------------------------------------------------------------------------------------------

    def _prepare(self, conversation_id: int, requires_window: bool) -> tuple[Conversation, Recipient]:
        self._client.require_configured()
        conversation = self._conversations.get(conversation_id)
        recipient = self._recipient_for(conversation)
        if requires_window and self._conversations.reply_window_expires_at(conversation) is None:
            raise ReplyWindowClosedError()
        return conversation, recipient

    def _recipient_for(self, conversation: Conversation) -> Recipient:
        contact_id = conversation.external_contact_id
        if contact_id is None:
            contact_id = phone_digits(whatsapp_number(self._persons.get(conversation.person_id)))
        if contact_id is None:
            raise ConversationContactRequiredError()
        return Recipient.from_contact_id(contact_id)

    def _dispatch(self, message: Message, deliver: Callable[[], str]) -> Message:
        try:
            external_message_id = deliver()
        except Exception as exc:
            # El mensaje ya está registrado: queda `failed` para que el personal vea que no salió.
            self._messages.mark_failed(message)
            logger.error(
                "Outbound message failed",
                extra={
                    "event": "message.send_failed",
                    "message_id": message.id,
                    "conversation_id": message.conversation_id,
                    "error": type(exc).__name__,
                },
            )
            if isinstance(exc, WhatsAppApiError) and exc.code == ERROR_REENGAGEMENT_WINDOW:
                raise ReplyWindowClosedError() from exc
            raise
        return self._messages.mark_accepted(message, external_message_id)

    @staticmethod
    def _validate_upload(content: bytes, content_type: str | None, file_name: str | None) -> tuple[str, str]:
        """Valida tipo MIME, extensión, firma y tamaño; devuelve (tipo de mensaje, MIME)."""
        mime = base_mime(content_type)
        kind = kind_for_mime(mime)
        if kind is None:
            raise MediaValidationError("Tipo de archivo no admitido por WhatsApp")
        max_bytes, allowed = MEDIA_RULES[kind]
        if not content:
            raise MediaValidationError("El archivo está vacío")
        if len(content) > max_bytes:
            raise MediaValidationError(f"El archivo supera el máximo de {max_bytes // (1024 * 1024)} MB para este tipo")
        extension = os.path.splitext(file_name or "")[1].lower()
        if extension not in allowed[mime]:
            raise MediaValidationError("La extensión del archivo no corresponde a su tipo")
        if not matches_signature(mime, content):
            raise MediaValidationError("El contenido del archivo no corresponde a su tipo")
        return kind, mime
