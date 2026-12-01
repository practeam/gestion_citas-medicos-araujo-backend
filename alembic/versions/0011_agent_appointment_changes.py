"""Agente de citas (spec 31): contador de cambios por conversación.

Agrega a `conversation_agent_context` el tope diario de cancelaciones y reprogramaciones
(`changes_day`, `changes_today`). Aditiva: no toca `appointment` ni ninguna otra tabla.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("conversation_agent_context") as batch:
        batch.add_column(sa.Column("changes_day", sa.Date(), nullable=True))
        batch.add_column(sa.Column("changes_today", sa.Integer(), server_default="0", nullable=False))
        batch.create_check_constraint("changes_today_non_negative", "changes_today >= 0")


def downgrade() -> None:
    with op.batch_alter_table("conversation_agent_context") as batch:
        batch.drop_constraint("changes_today_non_negative", type_="check")
        batch.drop_column("changes_today")
        batch.drop_column("changes_day")
