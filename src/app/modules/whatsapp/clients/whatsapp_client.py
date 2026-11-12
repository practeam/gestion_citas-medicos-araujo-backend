"""Cliente de la WhatsApp Business Cloud API (Graph API de Meta).

Solo habla con Meta: no conoce conversaciones, mensajes ni la base de datos. El token de acceso se
envía únicamente en la cabecera `Authorization` y nunca se registra en los logs.

Reintentos controlados: un envío de mensaje **no es idempotente** (reintentarlo tras un tiempo de espera
podría duplicarlo en el teléfono del contacto), así que solo se reintenta cuando la solicitud no llegó
a Meta (error de conexión) o Meta la rechazó por límite de tasa (429). Las operaciones idempotentes
(consultar, descargar o subir un archivo) también se reintentan ante 5xx y tiempos de espera.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings
from app.modules.whatsapp.whatsapp_constants import GRAPH_API_BASE_URL
from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError, WhatsAppNotConfiguredError

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
RATE_LIMIT_PAUSE_SECONDS = 1.0


@dataclass(frozen=True)
class Recipient:
    """Destinatario: número (`wa_id`, solo dígitos) o, si el usuario oculta su número, su BSUID."""

    wa_id: str | None = None
    bsuid: str | None = None

    @classmethod
    def from_contact_id(cls, contact_id: str) -> "Recipient":
        return cls(wa_id=contact_id) if contact_id.isdigit() else cls(bsuid=contact_id)


@dataclass(frozen=True)
class MediaDescriptor:
    url: str
    mime_type: str
    file_size: int | None


class WhatsAppClient:
    def __init__(
        self,
        settings: Settings,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._http = http or httpx.Client(timeout=httpx.Timeout(10.0, read=30.0))
        self._sleep = sleep

    # --- configuración --------------------------------------------------------------------------

    @property
    def is_configured(self) -> bool:
        s = self._settings
        return bool(s.whatsapp_access_token and s.whatsapp_phone_number_id and s.whatsapp_api_version)

    def require_configured(self) -> None:
        if not self.is_configured:
            raise WhatsAppNotConfiguredError()

    def _url(self, path: str) -> str:
        return f"{GRAPH_API_BASE_URL}/{self._settings.whatsapp_api_version}/{path}"

    @property
    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._settings.whatsapp_access_token}"}

    # --- envío ------------------------------------------------------------------------------------

    def send_text(self, recipient: Recipient, body: str) -> str:
        return self._send(recipient, "text", {"preview_url": False, "body": body})

    def send_media(
        self, recipient: Recipient, kind: str, media_id: str, caption: str | None, filename: str | None
    ) -> str:
        """`kind`: `image`, `audio` o `document`. Los audios no admiten pie de foto."""
        content: dict[str, Any] = {"id": media_id}
        if caption and kind in ("image", "document"):
            content["caption"] = caption
        if filename and kind == "document":
            content["filename"] = filename
        return self._send(recipient, kind, content)

    def send_template(
        self, recipient: Recipient, name: str, language_code: str, components: list[dict[str, Any]] | None
    ) -> str:
        template: dict[str, Any] = {"name": name, "language": {"code": language_code}}
        if components:
            template["components"] = components
        return self._send(recipient, "template", template)

    def _send(self, recipient: Recipient, message_type: str, content: dict[str, Any]) -> str:
        """Envía el mensaje y devuelve su `wamid` (que Meta haya aceptado el mensaje no implica entrega)."""
        self.require_configured()
        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "type": message_type,
            message_type: content,
        }
        if recipient.wa_id:
            payload["to"] = recipient.wa_id
        elif recipient.bsuid:
            payload["recipient"] = recipient.bsuid  # sin `to`, según la documentación de Meta
        else:
            raise WhatsAppApiError("No se indicó el destinatario")
        response = self._request(
            "POST",
            self._url(f"{self._settings.whatsapp_phone_number_id}/messages"),
            idempotent=False,
            json=payload,
        )
        try:
            return str(response.json()["messages"][0]["id"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            logger.error("Unexpected WhatsApp send response", extra={"event": "whatsapp.bad_response"})
            # Meta respondió 2xx: el mensaje pudo haber salido aunque no se lea su identificador.
            raise WhatsAppApiError("Respuesta inesperada de WhatsApp", outcome_unknown=True) from exc

    # --- multimedia -------------------------------------------------------------------------------

    def upload_media(self, content: bytes, mime_type: str, filename: str) -> str:
        """Sube un archivo a WhatsApp y devuelve su `media_id` (válido 30 días)."""
        self.require_configured()
        response = self._request(
            "POST",
            self._url(f"{self._settings.whatsapp_phone_number_id}/media"),
            idempotent=True,
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": (filename, content, mime_type)},
        )
        try:
            return str(response.json()["id"])
        except (ValueError, KeyError, TypeError) as exc:
            raise WhatsAppApiError("Respuesta inesperada de WhatsApp") from exc

    def get_media(self, media_id: str) -> MediaDescriptor:
        """URL temporal (5 minutos) y metadatos de un archivo recibido."""
        self.require_configured()
        response = self._request("GET", self._url(media_id), idempotent=True)
        try:
            data = response.json()
            url = str(data["url"])
            mime = str(data["mime_type"])
            size = int(data["file_size"]) if data.get("file_size") is not None else None
        except (ValueError, KeyError, TypeError) as exc:
            raise WhatsAppApiError("Respuesta inesperada de WhatsApp") from exc
        if not url.startswith("https://"):
            raise WhatsAppApiError("La URL del archivo no es segura")
        return MediaDescriptor(url=url, mime_type=mime, file_size=size)

    def download_media(self, url: str, max_bytes: int) -> bytes:
        """Descarga autenticada con tope de tamaño: aborta en cuanto se supera `max_bytes`."""
        self.require_configured()
        last_error: WhatsAppApiError | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                with self._http.stream("GET", url, headers=self._auth) as response:
                    if response.status_code >= 400:
                        last_error = self._error_from(response)
                        if response.status_code < 500:
                            raise last_error
                    else:
                        chunks: list[bytes] = []
                        total = 0
                        for chunk in response.iter_bytes():
                            total += len(chunk)
                            if total > max_bytes:
                                raise WhatsAppApiError("El archivo supera el tamaño permitido")
                            chunks.append(chunk)
                        return b"".join(chunks)
            except httpx.TransportError as exc:
                logger.warning(
                    "WhatsApp media download failed",
                    extra={"event": "whatsapp.download_failed", "attempt": attempt, "error": type(exc).__name__},
                )
                last_error = WhatsAppApiError("No se pudo descargar el archivo de WhatsApp")
            if attempt < MAX_ATTEMPTS:
                self._sleep(0.2 * attempt)
        raise last_error or WhatsAppApiError("No se pudo descargar el archivo de WhatsApp")

    # --- transporte -------------------------------------------------------------------------------

    def _request(self, method: str, url: str, idempotent: bool, **kwargs: Any) -> httpx.Response:
        last_error: WhatsAppApiError | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = self._http.request(method, url, headers=self._auth, **kwargs)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                retryable = True  # la solicitud no llegó a Meta
                last_error = WhatsAppApiError("No se pudo conectar con WhatsApp")
                self._log_transport(attempt, exc)
            except httpx.TransportError as exc:
                retryable = idempotent  # puede haber llegado: solo se repite lo que no duplica efectos
                last_error = WhatsAppApiError("WhatsApp no respondió a tiempo", outcome_unknown=not idempotent)
                self._log_transport(attempt, exc)
            else:
                if response.status_code < 400:
                    return response
                last_error = self._error_from(response)
                last_error.outcome_unknown = not idempotent and response.status_code >= 500
                retryable = response.status_code == 429 or (idempotent and response.status_code >= 500)
                if not retryable:
                    raise last_error
            if not retryable or attempt == MAX_ATTEMPTS:
                break
            self._sleep(RATE_LIMIT_PAUSE_SECONDS * attempt)
        assert last_error is not None
        raise last_error

    @staticmethod
    def _log_transport(attempt: int, exc: Exception) -> None:
        logger.warning(
            "WhatsApp request failed",
            extra={"event": "whatsapp.transport_error", "attempt": attempt, "error": type(exc).__name__},
        )

    @staticmethod
    def _error_from(response: httpx.Response) -> WhatsAppApiError:
        """Convierte la respuesta de error de la Graph API; registra código y `fbtrace_id`, nunca secretos."""
        code: int | None = None
        trace_id = None
        try:
            error = response.json().get("error", {})
            code = error.get("code")
            trace_id = error.get("fbtrace_id")
        except (ValueError, AttributeError):
            pass
        logger.error(
            "WhatsApp API error",
            extra={
                "event": "whatsapp.api_error",
                "status_code": response.status_code,
                "error_code": code,
                "fbtrace_id": trace_id,
            },
        )
        # El texto de Meta no se reenvía al consumidor (podría incluir datos del contacto): solo el código.
        message = f"WhatsApp rechazó la solicitud (código {code})" if code else "WhatsApp rechazó la solicitud"
        return WhatsAppApiError(message, status=response.status_code, code=code)
