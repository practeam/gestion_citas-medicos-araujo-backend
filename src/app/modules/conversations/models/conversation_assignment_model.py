from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Identity, text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base


class ConversationAssignment(Base):
    __tablename__ = "conversation_assignment"

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversation.id", ondelete="RESTRICT")
    )
    staff_member_id: Mapped[int] = mapped_column(
        ForeignKey("staff_member.id", ondelete="RESTRICT")
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
