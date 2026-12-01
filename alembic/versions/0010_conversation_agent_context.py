"""Agente de citas (spec 30): tabla `conversation_agent_context`.

Estado del agente por conversación: paciente activo, nivel de verificación de identidad y contadores de
seguridad. No toca ninguna otra tabla.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

IDENTITY_STATUSES = ("unidentified", "pending_verification", "verified")


def upgrade() -> None:
    identity_list = ", ".join(f"'{status}'" for status in IDENTITY_STATUSES)
    op.create_table(
        "conversation_agent_context",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("identity_status", sa.String(length=30), server_default="unidentified", nullable=False),
        sa.Column("pending_person_id", sa.Integer(), nullable=True),
        sa.Column("verification_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("verification_locked", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("bookings_day", sa.Date(), nullable=True),
        sa.Column("bookings_today", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_conversation_agent_context"),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversation.id"],
            name="fk_conversation_agent_context_conversation_id_conversation", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patient.id"], name="fk_conversation_agent_context_patient_id_patient", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["pending_person_id"], ["person.id"],
            name="fk_conversation_agent_context_pending_person_id_person", ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("conversation_id", name="uq_conversation_agent_context_conversation_id"),
        sa.CheckConstraint(f"identity_status IN ({identity_list})", name="identity_status_valid"),
        sa.CheckConstraint("verification_attempts >= 0", name="verification_attempts_non_negative"),
        sa.CheckConstraint("bookings_today >= 0", name="bookings_today_non_negative"),
    )


def downgrade() -> None:
    op.drop_table("conversation_agent_context")
