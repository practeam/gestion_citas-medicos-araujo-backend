"""Agente conversacional (spec 29): responsable de la conversación y cola `agent_job`.

- `conversation.handler` (`ai`/`staff`), `handoff_requested_at` y `handoff_reason`. Las conversaciones
  existentes quedan en `staff`: el comportamiento manual no cambia.
- Tabla `agent_job`: cola persistente de trabajos del agente (un solo trabajo activo por conversación).

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

STATUSES = ("queued", "processing", "completed", "failed", "skipped")


def upgrade() -> None:
    with op.batch_alter_table("conversation") as batch:
        batch.add_column(sa.Column("handler", sa.String(length=10), server_default="staff", nullable=False))
        batch.add_column(sa.Column("handoff_requested_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("handoff_reason", sa.String(length=30), nullable=True))
        batch.create_check_constraint("handler_valid", "handler IN ('ai', 'staff')")

    status_list = ", ".join(f"'{status}'" for status in STATUSES)
    op.create_table(
        "agent_job",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("trigger_message_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_agent_job"),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversation.id"], name="fk_agent_job_conversation_id_conversation", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["trigger_message_id"], ["message.id"], name="fk_agent_job_trigger_message_id_message", ondelete="RESTRICT"
        ),
        sa.CheckConstraint(f"status IN ({status_list})", name="status_valid"),
        sa.CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
    )
    op.create_index(
        "uq_agent_job_active_conversation",
        "agent_job",
        ["conversation_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('queued', 'processing')"),
        postgresql_where=sa.text("status IN ('queued', 'processing')"),
    )
    op.create_index("ix_agent_job_status_next_attempt_at", "agent_job", ["status", "next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_agent_job_status_next_attempt_at", table_name="agent_job")
    op.drop_index("uq_agent_job_active_conversation", table_name="agent_job")
    op.drop_table("agent_job")
    with op.batch_alter_table("conversation") as batch:
        batch.drop_constraint("handler_valid", type_="check")
        batch.drop_column("handoff_reason")
        batch.drop_column("handoff_requested_at")
        batch.drop_column("handler")
