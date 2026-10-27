from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base


class StaffSpecialty(Base):
    __tablename__ = "staff_specialty"

    staff_member_id: Mapped[int] = mapped_column(
        ForeignKey("staff_member.id", ondelete="RESTRICT"), primary_key=True
    )
    specialty_id: Mapped[int] = mapped_column(
        ForeignKey("specialty.id", ondelete="RESTRICT"), primary_key=True
    )
