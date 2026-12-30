"""Contratos del módulo: carga del webhook de Meta (tolerante) y solicitudes de envío (estrictas).

La carga del webhook sigue el contrato de Meta, no el de la API interna: se modela solo lo que el
sistema consume y se ignora el resto (`extra="ignore"`), para que campos nuevos de Meta no rompan la
recepción. Los campos sin garantía en la documentación (`from`, `wa_id`) son opcionales porque un
usuario con nombre de usuario puede no exponer su número; en ese caso se usa su BSUID.
"""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class WebhookText(_Lenient):
    body: str = ""


class WebhookButton(_Lenient):
    """Respuesta rápida de una plantilla (p. ej. los botones del recordatorio)."""

    text: str = ""


class WebhookMedia(_Lenient):
    id: str | None = None
    mime_type: str | None = None
    sha256: str | None = None
    caption: str | None = None
    filename: str | None = None
    voice: bool | None = None


class WebhookMessage(_Lenient):
    sender: str | None = Field(default=None, alias="from")
    from_user_id: str | None = None
    id: str
    timestamp: str | None = None
    type: str = "unknown"
    text: WebhookText | None = None
    button: WebhookButton | None = None
    image: WebhookMedia | None = None
    audio: WebhookMedia | None = None
    document: WebhookMedia | None = None


class WebhookProfile(_Lenient):
    name: str | None = None


class WebhookContact(_Lenient):
    wa_id: str | None = None
    user_id: str | None = None
    profile: WebhookProfile | None = None


class WebhookErrorData(_Lenient):
    details: str | None = None


class WebhookStatusError(_Lenient):
    code: int | None = None
    title: str | None = None
    error_data: WebhookErrorData | None = None


class WebhookStatus(_Lenient):
    id: str
    status: str
    timestamp: str | None = None
    recipient_id: str | None = None
    errors: list[WebhookStatusError] = Field(default_factory=list)


class WebhookMetadata(_Lenient):
    phone_number_id: str | None = None


class WebhookValue(_Lenient):
    metadata: WebhookMetadata | None = None
    contacts: list[WebhookContact] = Field(default_factory=list)
    messages: list[WebhookMessage] = Field(default_factory=list)
    statuses: list[WebhookStatus] = Field(default_factory=list)


class WebhookChange(_Lenient):
    field: str = ""
    value: WebhookValue = Field(default_factory=WebhookValue)


class WebhookEntry(_Lenient):
    id: str | None = None
    changes: list[WebhookChange] = Field(default_factory=list)


class WebhookPayload(_Lenient):
    object: str = ""
    entry: list[WebhookEntry] = Field(default_factory=list)


class WebhookResult(BaseModel):
    """Resumen del lote procesado (el contrato de Meta solo exige un 200)."""

    messages_processed: int
    messages_duplicated: int
    statuses_processed: int


# --- envío -----------------------------------------------------------------------------------------

TemplateName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,512}$")]
LanguageCode = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(_[A-Z]{2})?$")]


class TemplateMessageRequest(BaseModel):
    """Plantilla aprobada en Meta. `components` sigue el formato de la Graph API (parámetros del cuerpo, etc.)."""

    model_config = ConfigDict(extra="forbid")

    template_name: TemplateName
    language_code: LanguageCode
    components: list[dict[str, Any]] | None = Field(default=None, max_length=10)

