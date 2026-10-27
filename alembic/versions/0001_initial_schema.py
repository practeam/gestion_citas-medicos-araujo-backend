"""Esquema inicial (spec 00): las 22 entidades del modelo de datos.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    ]


def _is_active() -> sa.Column:
    return sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False)


def _fk(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [target], ondelete="RESTRICT")


def upgrade() -> None:
    op.create_table(
        "person",
        _id(),
        sa.Column("document_type", sa.String(30), nullable=False),
        sa.Column("document_number", sa.String(30), nullable=False),
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("maternal_last_name", sa.String(100)),
        sa.Column("birth_date", sa.Date()),
        sa.Column("phone", sa.String(30)),
        sa.Column("email", sa.String(254)),
        _is_active(),
        sa.Column("password_hash", sa.String(255)),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_type", "document_number", name="uq_person_document"),
    )

    op.create_table(
        "role",
        _id(),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.Text()),
        _is_active(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "permission",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        _is_active(),
        sa.Column("description", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "special_condition",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "specialty",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()),
        _is_active(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "clinic",
        _id(),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("time_zone", sa.String(64), server_default="America/Lima", nullable=False),
        _is_active(),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "procedure",
        _id(),
        sa.Column("parent_procedure_id", sa.Integer()),
        sa.Column("code", sa.String(50)),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("base_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("base_duration_minutes", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text()),
        _is_active(),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("parent_procedure_id", "procedure.id"),
        sa.UniqueConstraint("code"),
        sa.CheckConstraint("base_price >= 0", name="base_price_non_negative"),
        sa.CheckConstraint("base_duration_minutes > 0", name="base_duration_positive"),
    )

    op.create_table(
        "patient",
        _id(),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column(
            "registered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("allows_reminders", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
        _fk("person_id", "person.id"),
        sa.UniqueConstraint("person_id"),
    )

    op.create_table(
        "staff_member",
        _id(),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("hire_date", sa.Date()),
        sa.Column("employment_status", sa.String(30), server_default="active", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        _fk("person_id", "person.id"),
        sa.UniqueConstraint("person_id"),
    )

    op.create_table(
        "staff_role",
        sa.Column("staff_member_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("staff_member_id", "role_id"),
        _fk("staff_member_id", "staff_member.id"),
        _fk("role_id", "role.id"),
    )

    op.create_table(
        "role_permission",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
        _fk("role_id", "role.id"),
        _fk("permission_id", "permission.id"),
    )

    op.create_table(
        "patient_special_condition",
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("special_condition_id", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.PrimaryKeyConstraint("patient_id", "special_condition_id"),
        _fk("patient_id", "patient.id"),
        _fk("special_condition_id", "special_condition.id"),
    )

    op.create_table(
        "staff_specialty",
        sa.Column("staff_member_id", sa.Integer(), nullable=False),
        sa.Column("specialty_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("staff_member_id", "specialty_id"),
        _fk("staff_member_id", "staff_member.id"),
        _fk("specialty_id", "specialty.id"),
    )

    op.create_table(
        "appointment",
        _id(),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("staff_member_id", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("reason", sa.Text()),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("patient_id", "patient.id"),
        _fk("staff_member_id", "staff_member.id"),
        sa.CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
    )
    op.create_index(
        "ix_appointment_staff_member_id_starts_at_ends_at",
        "appointment",
        ["staff_member_id", "starts_at", "ends_at"],
    )
    op.create_index("ix_appointment_patient_id_starts_at", "appointment", ["patient_id", "starts_at"])

    op.create_table(
        "appointment_detail",
        _id(),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("procedure_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), server_default="1", nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
        _fk("appointment_id", "appointment.id"),
        _fk("procedure_id", "procedure.id"),
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
        sa.CheckConstraint("duration_minutes > 0", name="duration_positive"),
    )

    op.create_table(
        "clinic_schedule",
        _id(),
        sa.Column("clinic_id", sa.Integer(), nullable=False),
        sa.Column("day_of_week", sa.SmallInteger(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date()),
        _is_active(),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("clinic_id", "clinic.id"),
    )

    op.create_table(
        "staff_schedule",
        _id(),
        sa.Column("staff_member_id", sa.Integer(), nullable=False),
        sa.Column("day_of_week", sa.SmallInteger(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date()),
        _is_active(),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("staff_member_id", "staff_member.id"),
    )

    op.create_table(
        "schedule_exception",
        _id(),
        sa.Column("clinic_id", sa.Integer()),
        sa.Column("staff_member_id", sa.Integer()),
        sa.Column("exception_type", sa.String(40), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("clinic_id", "clinic.id"),
        _fk("staff_member_id", "staff_member.id"),
        sa.CheckConstraint("(clinic_id IS NULL) <> (staff_member_id IS NULL)", name="exactly_one_owner"),
        sa.CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
    )

    op.create_table(
        "schedule_override",
        _id(),
        sa.Column("clinic_id", sa.Integer()),
        sa.Column("staff_member_id", sa.Integer()),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text()),
        _is_active(),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("clinic_id", "clinic.id"),
        _fk("staff_member_id", "staff_member.id"),
        sa.CheckConstraint("(clinic_id IS NULL) <> (staff_member_id IS NULL)", name="exactly_one_owner"),
        sa.CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
    )

    op.create_table(
        "conversation",
        _id(),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(30), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("person_id", "person.id"),
    )

    op.create_table(
        "message",
        _id(),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("sender_type", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("message_type", sa.String(30), server_default="text", nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("delivery_status", sa.String(30), nullable=False),
        sa.Column("external_message_id", sa.String(255)),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        _fk("conversation_id", "conversation.id"),
        sa.CheckConstraint("direction IN ('inbound', 'outbound')", name="direction_valid"),
        sa.CheckConstraint("sender_type IN ('person', 'ai', 'staff')", name="sender_type_valid"),
    )
    op.create_index("ix_message_conversation_id_created_at", "message", ["conversation_id", "created_at"])

    op.create_table(
        "conversation_assignment",
        _id(),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("staff_member_id", sa.Integer(), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id"),
        _fk("conversation_id", "conversation.id"),
        _fk("staff_member_id", "staff_member.id"),
    )


def downgrade() -> None:
    for table in (
        "conversation_assignment",
        "message",
        "conversation",
        "schedule_override",
        "schedule_exception",
        "staff_schedule",
        "clinic_schedule",
        "appointment_detail",
        "appointment",
        "staff_specialty",
        "patient_special_condition",
        "role_permission",
        "staff_role",
        "staff_member",
        "patient",
        "procedure",
        "clinic",
        "specialty",
        "special_condition",
        "permission",
        "role",
        "person",
    ):
        op.drop_table(table)
