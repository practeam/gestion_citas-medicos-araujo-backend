from sqlalchemy import Boolean, Identity, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base


class Clinic(Base):
    __tablename__ = "clinic"

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    time_zone: Mapped[str] = mapped_column(String(64), server_default="America/Lima")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())
