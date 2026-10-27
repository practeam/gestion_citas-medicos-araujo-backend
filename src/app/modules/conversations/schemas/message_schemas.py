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
    """Mensaje saliente interno. La dirección (`outbound`), el estado (`queued`) y el tipo (`text`)
    los fija el backend; no se acepta `person` como remitente (los entrantes llegan por webhook)."""

    model_config = ConfigDict(extra="forbid")

    content: MessageText
    sender_type: OutboundSender


class DeliveryStatusRequest(BaseModel):
    """Evento de entrega del proveedor. `occurred_at` (opcional, con zona horaria) fecha el evento."""

    model_config = ConfigDict(extra="forbid")

    delivery_status: DeliveryUpdate
    occurred_at: UTCDatetime | None = None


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
    created_at: datetime
    updated_at: datetime
