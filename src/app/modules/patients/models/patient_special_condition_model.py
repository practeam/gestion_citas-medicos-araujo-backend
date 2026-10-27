from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database.base import Base


class PatientSpecialCondition(Base):
    __tablename__ = "patient_special_condition"

    patient_id: Mapped[int] = mapped_column(
        ForeignKey("patient.id", ondelete="RESTRICT"), primary_key=True
    )
    special_condition_id: Mapped[int] = mapped_column(
        ForeignKey("special_condition.id", ondelete="RESTRICT"), primary_key=True
    )
    notes: Mapped[str | None] = mapped_column(Text)
