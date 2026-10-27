from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Identity, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin
from app.shared.database.types import UTCDateTime


class ScheduleOverride(TimestampMixin, Base):
    __tablename__ = "schedule_override"
    __table_args__ = (
        CheckConstraint(
            "(clinic_id IS NULL) <> (staff_member_id IS NULL)", name="exactly_one_owner"
        ),
        CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    clinic_id: Mapped[int | None] = mapped_column(ForeignKey("clinic.id", ondelete="RESTRICT"))
    staff_member_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_member.id", ondelete="RESTRICT")
    )
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime())
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime())
    reason: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
