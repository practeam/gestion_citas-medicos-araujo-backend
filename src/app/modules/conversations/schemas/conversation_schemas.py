from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.conversations.conversation_constants import Channel, ConversationStatus


class ConversationCreateRequest(BaseModel):
    """Uso interno: `started_at`, estado y marcas de tiempo los fija el backend."""

    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(gt=0)
    channel: Channel


class ConversationStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ConversationStatus


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    person_id: int
    channel: str
    status: str
    started_at: datetime
    closed_at: datetime | None
    external_contact_id: str | None
    last_message_at: datetime | None
    last_inbound_at: datetime | None
    handler: str
    handoff_requested_at: datetime | None
    handoff_reason: str | None
    created_at: datetime
    updated_at: datetime


class InboxLastMessage(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    direction: str
    message_type: str
    content: str
    delivery_status: str
    created_at: datetime


class InboxItem(BaseModel):
    """Fila de la bandeja de atención: conversación + contacto + asignación + último mensaje."""

    id: int
    person_id: int
    channel: str
    status: str
    contact_name: str
    contact_phone: str | None
    external_contact_id: str | None
    assigned_staff_member_id: int | None
    last_message_at: datetime | None
    last_inbound_at: datetime | None
    reply_window_open: bool
    reply_window_expires_at: datetime | None
    handler: str
    handoff_requested_at: datetime | None
    handoff_reason: str | None
    last_message: InboxLastMessage | None
