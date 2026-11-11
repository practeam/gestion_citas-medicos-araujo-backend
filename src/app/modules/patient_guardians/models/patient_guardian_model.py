from sqlalchemy import Enum, ForeignKey, Identity, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.patient_guardians.patient_guardian_constants import GuardianRelationship
from app.shared.database.base import Base, TimestampMixin


class PatientGuardian(TimestampMixin, Base):
    """Relación N:M entre un paciente y la persona que actúa como su apoderado.

    No duplica datos personales (se leen de `person`) y no guarda roles ni permisos.
    """

    __tablename__ = "patient_guardian"
    __table_args__ = (
        UniqueConstraint("patient_id", "person_id", name="uq_patient_guardian_patient_id_person_id"),
        Index("ix_patient_guardian_person_id", "person_id"),  # GET /persons/{id}/patients
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient.id", ondelete="RESTRICT"))
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="RESTRICT"))
    # ENUM portable: VARCHAR + CHECK (funciona igual en PostgreSQL y SQLite, y añadir valores no exige ALTER TYPE).
    relationship: Mapped[GuardianRelationship] = mapped_column(
        Enum(
            GuardianRelationship,
            name="relationship",
            native_enum=False,
            create_constraint=True,
            length=30,
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
