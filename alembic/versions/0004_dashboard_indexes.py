"""Índices para el dashboard (spec 24).

Los índices existentes de `appointment` empiezan por `staff_member_id` o `patient_id`, por lo que no sirven
para filtrar solo por rango de `starts_at`. `patient.registered_at` no tenía índice.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_appointment_starts_at_status", "appointment", ["starts_at", "status"])
    op.create_index("ix_patient_registered_at", "patient", ["registered_at"])


def downgrade() -> None:
    op.drop_index("ix_patient_registered_at", table_name="patient")
    op.drop_index("ix_appointment_starts_at_status", table_name="appointment")
