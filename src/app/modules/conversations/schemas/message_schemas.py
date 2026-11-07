from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.modules.conversations.conversation_constants import MAX_MESSAGE_LENGTH
from app.shared.schemas.temporal import UTCDatetime

# Mensajes de texto: se rechaza el contenido vacío o solo con espacios; el contenido no se edita después.
MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_LENGTH)]

OutboundSender = Literal["ai", "staff"]
DeliveryUpdate = Literal["sent", "delivered", "read", "failed"]
Direction = Literal["inbound", "outbound"]
SenderType = Literal["person", "ai", "staff"]
DeliveryStatus = Literal["received", "queued", "sent", "delivered", "read", "failed"]


class OutboundMessageCreateRequest(BaseModel):
    """Mensaje de texto saliente. La dirección (`outbound`), el estado y el tipo (`text`) los fija el
    backend; no se acepta `person` como remitente (los entrantes llegan por webhook). Sin IA en esta
    fase, el remitente es siempre el personal: `sender_type` se admite solo por compatibilidad."""

    model_config = ConfigDict(extra="forbid")

    content: MessageText
    sender_type: OutboundSender = "staff"


class DeliveryStatusRequest(BaseModel):
    """Evento de entrega del proveedor. `occurred_at` (opcional, con zona horaria) fecha el evento."""

    model_config = ConfigDict(extra="forbid")

    delivery_status: DeliveryUpdate
    occurred_at: UTCDatetime | None = None


class MessageMediaResponse(BaseModel):
    """Metadatos del adjunto. El archivo se obtiene en `GET .../messages/{message_id}/media`;
    nunca se expone la clave interna de almacenamiento."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    mime_type: str
    file_name: str | None
    file_size_bytes: int | None
    is_stored: bool


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    direction: str
    sender_type: str
    content: str
    message_type: str
    sent_at: datetime | None
    delivery_status: str
    external_message_id: str | None
    media: MessageMediaResponse | None = None
    created_at: datetime
    updated_at: datetime
