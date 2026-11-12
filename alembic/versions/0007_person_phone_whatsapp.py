"""Número de WhatsApp de la persona: columna `person.phone_whatsapp`.

`phone` queda como teléfono de contacto/llamadas y `phone_whatsapp` es el número que usa el módulo de
WhatsApp. Las personas que ya tenían una conversación de WhatsApp conservan su número en el campo nuevo
(antes se guardaba en `phone`).

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("person", sa.Column("phone_whatsapp", sa.String(length=30), nullable=True))
    op.execute(
        "UPDATE person SET phone_whatsapp = phone "
        "WHERE phone IS NOT NULL AND id IN (SELECT person_id FROM conversation WHERE channel = 'whatsapp')"
    )


def downgrade() -> None:
    op.drop_column("person", "phone_whatsapp")
