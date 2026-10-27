from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Identity, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin


class StaffMember(TimestampMixin, Base):
    __tablename__ = "staff_member"

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    person_id: Mapped[int] = mapped_column(
        ForeignKey("person.id", ondelete="RESTRICT"), unique=True
    )
    employee_number: Mapped[str | None] = mapped_column(String(30), unique=True)
    hire_date: Mapped[date | None] = mapped_column(Date)
    employment_status: Mapped[str] = mapped_column(String(30), server_default="active")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
