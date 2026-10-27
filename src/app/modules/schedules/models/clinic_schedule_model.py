from datetime import date, time

from sqlalchemy import Boolean, Date, ForeignKey, Identity, SmallInteger, Time, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin


class ClinicSchedule(TimestampMixin, Base):
    __tablename__ = "clinic_schedule"

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinic.id", ondelete="RESTRICT"))
    day_of_week: Mapped[int] = mapped_column(SmallInteger)
    starts_at: Mapped[time] = mapped_column(Time)
    ends_at: Mapped[time] = mapped_column(Time)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
