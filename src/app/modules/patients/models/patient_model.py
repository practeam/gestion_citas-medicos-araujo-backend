from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Identity, Index, String, Text, text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin
from app.shared.database.types import UTCDateTime


class Patient(TimestampMixin, Base):
    __tablename__ = "patient"
    # Dashboard (spec 24): conteos y series por `registered_at`.
    __table_args__ = (Index("ix_patient_registered_at", "registered_at"),)

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", ondelete="RESTRICT"), unique=True
    )
    patient_number: Mapped[str | None] = mapped_column(String(30), unique=True)
    registered_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=text("CURRENT_TIMESTAMP")
    )
    allows_reminders: Mapped[bool] = mapped_column(Boolean, server_default=true())
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
