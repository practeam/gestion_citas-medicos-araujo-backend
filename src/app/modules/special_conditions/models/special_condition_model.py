from sqlalchemy import Identity, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base


class SpecialCondition(Base):
    __tablename__ = "special_condition"

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
