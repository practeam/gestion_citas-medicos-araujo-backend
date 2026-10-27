from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.conversations.schemas.conversation_schemas import ConversationResponse


class AssignmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_member_id: int = Field(gt=0)


class AssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    staff_member_id: int
    assigned_at: datetime
    ended_at: datetime | None


class AssignedConversationResponse(ConversationResponse):
    """Conversación actualmente asignada a un miembro del personal."""

    assignment_id: int
    assigned_at: datetime
