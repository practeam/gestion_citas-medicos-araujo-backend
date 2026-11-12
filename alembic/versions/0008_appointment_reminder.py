"""Recordatorios de citas (spec 28): tabla `appointment_reminder`.

Registro de recordatorios y cola persistente de envíos (PostgreSQL). La unicidad
`(appointment_id, reminder_type)` se garantiza en la base de datos. No toca ninguna otra tabla.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

STATUSES = ("queued", "processing", "sent", "delivered", "failed", "uncertain", "skipped")


def upgrade() -> None:
    status_list = ", ".join(f"'{status}'" for status in STATUSES)
    op.create_table(
        "appointment_reminder",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("reminder_type", sa.String(length=30), nullable=False),
        sa.Column("channel", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_message_id", sa.String(length=255), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_appointment_reminder"),
        sa.ForeignKeyConstraint(
            ["appointment_id"], ["appointment.id"], name="fk_appointment_reminder_appointment_id_appointment", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patient.id"], name="fk_appointment_reminder_patient_id_patient", ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "appointment_id", "reminder_type", name="uq_appointment_reminder_appointment_id_reminder_type"
        ),
        sa.CheckConstraint(f"status IN ({status_list})", name="status_valid"),
        sa.CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
    )
    op.create_index(
        "ix_appointment_reminder_status_next_attempt_at", "appointment_reminder", ["status", "next_attempt_at"]
    )
    op.create_index("ix_appointment_reminder_external_message_id", "appointment_reminder", ["external_message_id"])


def downgrade() -> None:
    op.drop_index("ix_appointment_reminder_external_message_id", table_name="appointment_reminder")
    op.drop_index("ix_appointment_reminder_status_next_attempt_at", table_name="appointment_reminder")
    op.drop_table("appointment_reminder")
