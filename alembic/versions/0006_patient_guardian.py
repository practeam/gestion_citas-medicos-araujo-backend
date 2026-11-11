"""Apoderados de pacientes (spec 27): tabla `patient_guardian`.

Relación N:M entre `patient` y `person` con el parentesco (`relationship`, VARCHAR + CHECK). La unicidad
`(patient_id, person_id)` se garantiza en la base de datos. No toca ninguna otra tabla.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

RELATIONSHIPS = (
    "mother", "father", "brother", "sister", "grandfather", "grandmother", "uncle", "aunt",
    "husband", "wife", "son", "daughter", "legal_guardian", "other",
)  # fmt: skip


def upgrade() -> None:
    op.create_table(
        "patient_guardian",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column(
            "relationship",
            sa.Enum(*RELATIONSHIPS, name="relationship", native_enum=False, create_constraint=True, length=30),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_patient_guardian"),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patient.id"], name="fk_patient_guardian_patient_id_patient", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["person_id"], ["person.id"], name="fk_patient_guardian_person_id_person", ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("patient_id", "person_id", name="uq_patient_guardian_patient_id_person_id"),
    )
    op.create_index("ix_patient_guardian_person_id", "patient_guardian", ["person_id"])


def downgrade() -> None:
    op.drop_index("ix_patient_guardian_person_id", table_name="patient_guardian")
    op.drop_table("patient_guardian")
