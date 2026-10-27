from datetime import date

from sqlalchemy import Boolean, Date, Identity, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin


class Person(TimestampMixin, Base):
    __tablename__ = "person"
    __table_args__ = (
        UniqueConstraint("document_type", "document_number", name="uq_person_document"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    document_type: Mapped[str] = mapped_column(String(30))
    document_number: Mapped[str] = mapped_column(String(30))
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    maternal_last_name: Mapped[str | None] = mapped_column(String(100))
    birth_date: Mapped[date | None] = mapped_column(Date)
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(254))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    password_hash: Mapped[str | None] = mapped_column(String(255))
