"""Dobles en memoria de WhatsApp y R2: las pruebas no usan credenciales ni envían mensajes reales."""

import hashlib
import hmac
import json
import time

from app.core.config import Settings
from app.modules.whatsapp.clients.whatsapp_client import MediaDescriptor, Recipient
from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError
from app.shared.storage.r2_storage import StorageError, StorageObjectNotFoundError

PHONE_NUMBER_ID = "PHONE-ID-1"
APP_SECRET = "app-secret-de-pruebas"
VERIFY_TOKEN = "verify-token-de-pruebas"


def make_settings(**overrides) -> Settings:
    values = {
        "whatsapp_access_token": "token-de-pruebas",
        "whatsapp_phone_number_id": PHONE_NUMBER_ID,
        "whatsapp_business_account_id": "WABA-1",
        "whatsapp_app_secret": APP_SECRET,
        "whatsapp_verify_token": VERIFY_TOKEN,
        "whatsapp_api_version": "v27.0",
    }
    values.update(overrides)
    return Settings(**values)


class FakeWhatsAppClient:
    """Misma interfaz que `WhatsAppClient`; registra lo enviado y permite simular errores de Meta."""

    def __init__(self) -> None:
        self.configured = True
        self.sent: list[dict] = []  # {"kind", "recipient", ...}
        self.uploads: list[dict] = []
        self.inbound_media: dict[str, tuple[bytes, str]] = {}  # media_id -> (contenido, mime)
        self.send_error: WhatsAppApiError | None = None
        self.media_error: WhatsAppApiError | None = None
        self.downloads = 0
        self._counter = 0

    @property
    def is_configured(self) -> bool:
        return self.configured

    def require_configured(self) -> None:
        if not self.configured:
            from app.modules.whatsapp.whatsapp_exceptions import WhatsAppNotConfiguredError

            raise WhatsAppNotConfiguredError()

    def _next_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}.{self._counter}"

    def _send(self, record: dict) -> str:
        if self.send_error is not None:
            raise self.send_error
        self.sent.append(record)
        return self._next_id("wamid.out")

    def send_text(self, recipient: Recipient, body: str) -> str:
        return self._send({"kind": "text", "recipient": recipient, "body": body})

    def send_media(self, recipient, kind, media_id, caption, filename) -> str:
        return self._send(
            {"kind": kind, "recipient": recipient, "media_id": media_id, "caption": caption, "filename": filename}
        )

    def send_template(self, recipient, name, language_code, components) -> str:
        return self._send(
            {"kind": "template", "recipient": recipient, "name": name, "language": language_code, "components": components}
        )

    def upload_media(self, content: bytes, mime_type: str, filename: str) -> str:
        if self.media_error is not None:
            raise self.media_error
        self.uploads.append({"content": content, "mime_type": mime_type, "filename": filename})
        return self._next_id("media.up")

    def get_media(self, media_id: str) -> MediaDescriptor:
        if self.media_error is not None:
            raise self.media_error
        if media_id not in self.inbound_media:
            raise WhatsAppApiError("Media no encontrada", status=404, code=100)
        content, mime = self.inbound_media[media_id]
        return MediaDescriptor(url=f"https://lookaside.example/{media_id}", mime_type=mime, file_size=len(content))

    def download_media(self, url: str, max_bytes: int) -> bytes:
        self.downloads += 1
        if self.media_error is not None:
            raise self.media_error
        content, _ = self.inbound_media[url.rsplit("/", 1)[1]]
        if len(content) > max_bytes:
            raise WhatsAppApiError("El archivo supera el tamaño permitido")
        return content


class FakeStorage:
    """R2 en memoria con la interfaz de `R2Storage`."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.fail_uploads = False

    def upload(self, key: str, content: bytes, content_type: str) -> None:
        if self.fail_uploads:
            raise StorageError()
        self.objects[key] = (content, content_type)

    def download(self, key: str) -> bytes:
        if key not in self.objects:
            raise StorageObjectNotFoundError()
        return self.objects[key][0]

    def exists(self, key: str) -> bool:
        return key in self.objects

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def presigned_url(self, key: str, expires_in: int = 300) -> str:
        return f"https://r2.example/{key}?expires={expires_in}"


# --- construcción de cargas del webhook (contrato de Meta) ---------------------------------------------


def sign(body: bytes, secret: str = APP_SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def webhook_payload(messages: list[dict] | None = None, statuses: list[dict] | None = None, contacts=None,
                    phone_number_id: str = PHONE_NUMBER_ID, field: str = "messages") -> dict:  # fmt: skip
    value: dict = {"messaging_product": "whatsapp", "metadata": {"display_phone_number": "51900000000", "phone_number_id": phone_number_id}}
    if contacts is not None:
        value["contacts"] = contacts
    if messages is not None:
        value["messages"] = messages
    if statuses is not None:
        value["statuses"] = statuses
    return {"object": "whatsapp_business_account", "entry": [{"id": "WABA-1", "changes": [{"field": field, "value": value}]}]}


def contact(wa_id: str | None = "51987654321", name: str | None = "Ana Torres", user_id: str | None = None) -> dict:
    result: dict = {}
    if wa_id:
        result["wa_id"] = wa_id
    if user_id:
        result["user_id"] = user_id
    if name:
        result["profile"] = {"name": name}
    return result


def inbound_text(wamid: str, body: str = "Hola", sender: str | None = "51987654321", at: int | None = None, **extra) -> dict:
    message = {"id": wamid, "timestamp": str(at or int(time.time())), "type": "text", "text": {"body": body}, **extra}
    if sender:
        message["from"] = sender
    return message


def inbound_media(wamid: str, kind: str, media_id: str, mime: str, sender: str = "51987654321", at: int | None = None, **fields) -> dict:
    return {
        "from": sender, "id": wamid, "timestamp": str(at or int(time.time())), "type": kind,
        kind: {"id": media_id, "mime_type": mime, "sha256": "abc=", **fields},
    }  # fmt: skip


def status_event(wamid: str, status: str, at: int | None = None, errors: list[dict] | None = None) -> dict:
    event = {"id": wamid, "status": status, "timestamp": str(at or int(time.time())), "recipient_id": "51987654321"}
    if errors:
        event["errors"] = errors
    return event


def dumps(payload: dict) -> bytes:
    return json.dumps(payload, separators=(",", ":")).encode()
