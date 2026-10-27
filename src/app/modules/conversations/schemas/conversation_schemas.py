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
    created_at: datetime
    updated_at: datetime
