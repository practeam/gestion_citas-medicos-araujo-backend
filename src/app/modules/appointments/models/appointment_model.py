from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin
from app.shared.database.types import UTCDateTime


class Appointment(TimestampMixin, Base):
    __tablename__ = "appointment"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
        Index("ix_appointment_staff_member_id_starts_at_ends_at", "staff_member_id", "starts_at", "ends_at"),
        Index("ix_appointment_patient_id_starts_at", "patient_id", "starts_at"),
        # Dashboard (spec 24): rangos por `starts_at` sin filtrar por personal ni paciente, y conteo por estado.
        Index("ix_appointment_starts_at_status", "starts_at", "status"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient.id", ondelete="RESTRICT"))
    staff_member_id: Mapped[int] = mapped_column(
        ForeignKey("staff_member.id", ondelete="RESTRICT")
    )
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime())
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime())
    status: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str | None] = mapped_column(Text)
