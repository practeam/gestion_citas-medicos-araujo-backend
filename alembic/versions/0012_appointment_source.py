"""Origen de la cita (spec 32): columna `appointment.source`.

Distingue las citas agendadas por el paciente en WhatsApp (`whatsapp`) de las registradas por el personal
(`staff`), para que el personal las reconozca y las confirme. Las citas existentes quedan en `staff`: no se
guardaba su origen, así que las que agendó antes el asistente no se pueden distinguir.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("appointment") as batch:
        batch.add_column(sa.Column("source", sa.String(length=20), server_default="staff", nullable=False))
        batch.create_check_constraint("source_valid", "source IN ('staff', 'whatsapp')")


def downgrade() -> None:
    with op.batch_alter_table("appointment") as batch:
        batch.drop_constraint("source_valid", type_="check")
        batch.drop_column("source")
