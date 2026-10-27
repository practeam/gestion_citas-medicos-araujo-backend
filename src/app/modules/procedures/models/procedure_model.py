from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    String,
    Text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base, TimestampMixin


class Procedure(TimestampMixin, Base):
    __tablename__ = "procedure"
    __table_args__ = (
        CheckConstraint("base_price >= 0", name="base_price_non_negative"),
        CheckConstraint("base_duration_minutes > 0", name="base_duration_positive"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    parent_procedure_id: Mapped[int | None] = mapped_column(
        ForeignKey("procedure.id", ondelete="RESTRICT")
    )
    code: Mapped[str | None] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    base_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    base_duration_minutes: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
