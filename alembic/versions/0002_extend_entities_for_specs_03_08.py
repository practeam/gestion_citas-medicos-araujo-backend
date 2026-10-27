"""Amplía special_condition, specialty, clinic, person, patient y staff_member según las specs 03-08.

Cambios autorizados sobre el modelo original: columnas de estado/auditoría y los campos
de contacto que las specs exigen; person.document_* pasan a ser opcionales.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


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


def upgrade() -> None:
    with op.batch_alter_table("special_condition") as batch:
        batch.add_column(_is_active())
        for column in _timestamps():
            batch.add_column(column)

    with op.batch_alter_table("specialty") as batch:
        for column in _timestamps():
            batch.add_column(column)

    with op.batch_alter_table("clinic") as batch:
        batch.add_column(sa.Column("description", sa.Text()))
        batch.add_column(sa.Column("address", sa.String(255), server_default="", nullable=False))
        batch.add_column(sa.Column("phone", sa.String(30)))
        batch.add_column(sa.Column("email", sa.String(254)))
        for column in _timestamps():
            batch.add_column(column)
        batch.create_unique_constraint("uq_clinic_name", ["name"])
    with op.batch_alter_table("clinic") as batch:
        batch.alter_column("address", server_default=None)

    with op.batch_alter_table("person") as batch:
        batch.alter_column("document_type", existing_type=sa.String(30), nullable=True)
        batch.alter_column("document_number", existing_type=sa.String(30), nullable=True)
        batch.add_column(sa.Column("address", sa.String(255)))
        batch.create_check_constraint(
            "document_both_or_none", "(document_type IS NULL) = (document_number IS NULL)"
        )

    with op.batch_alter_table("patient") as batch:
        batch.add_column(sa.Column("patient_number", sa.String(30)))
        batch.add_column(_is_active())
        for column in _timestamps():
            batch.add_column(column)
        batch.create_unique_constraint("uq_patient_patient_number", ["patient_number"])

    with op.batch_alter_table("staff_member") as batch:
        batch.add_column(sa.Column("employee_number", sa.String(30)))
        batch.add_column(_is_active())
        for column in _timestamps():
            batch.add_column(column)
        batch.create_unique_constraint("uq_staff_member_employee_number", ["employee_number"])


def downgrade() -> None:
    with op.batch_alter_table("staff_member") as batch:
        batch.drop_constraint("uq_staff_member_employee_number", type_="unique")
        for name in ("updated_at", "created_at", "is_active", "employee_number"):
            batch.drop_column(name)

    with op.batch_alter_table("patient") as batch:
        batch.drop_constraint("uq_patient_patient_number", type_="unique")
        for name in ("updated_at", "created_at", "is_active", "patient_number"):
            batch.drop_column(name)

    # Falla si existen personas sin documento: deben completarse antes de revertir.
    with op.batch_alter_table("person") as batch:
        batch.drop_constraint("document_both_or_none", type_="check")
        batch.drop_column("address")
        batch.alter_column("document_number", existing_type=sa.String(30), nullable=False)
        batch.alter_column("document_type", existing_type=sa.String(30), nullable=False)

    with op.batch_alter_table("clinic") as batch:
        batch.drop_constraint("uq_clinic_name", type_="unique")
        for name in ("updated_at", "created_at", "email", "phone", "address", "description"):
            batch.drop_column(name)

    with op.batch_alter_table("specialty") as batch:
        batch.drop_column("updated_at")
        batch.drop_column("created_at")

    with op.batch_alter_table("special_condition") as batch:
        for name in ("updated_at", "created_at", "is_active"):
            batch.drop_column(name)
