from sqlalchemy import Boolean, Identity, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base


class Permission(Base):
    __tablename__ = "permission"

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    description: Mapped[str | None] = mapped_column(Text)
