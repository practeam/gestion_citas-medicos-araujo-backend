from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Identity, Text, text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base


class Patient(Base):
    __tablename__ = "patient"

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", ondelete="RESTRICT"), unique=True
    )
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    allows_reminders: Mapped[bool] = mapped_column(Boolean, server_default=true())
    notes: Mapped[str | None] = mapped_column(Text)
