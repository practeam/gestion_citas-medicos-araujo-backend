"""Mensajería WhatsApp (spec 25): contacto externo, actividad, adjuntos e índices de historial.

Solo toca las tablas de mensajería (`conversation`, `message`) y crea `message_media`.
La migración es **incremental e idempotente**: antes de cada cambio comprueba si la columna, el
índice o la tabla ya existen (la base de datos pudo recibir estos campos fuera de Alembic) y solo
agrega lo que falta. No elimina columnas ni recrea tablas.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

OPEN_CONTACT_PREDICATE = sa.text("status = 'open' AND external_contact_id IS NOT NULL")
EXTERNAL_ID_PREDICATE = sa.text("external_message_id IS NOT NULL")


def _inspector() -> sa.Inspector:
    return sa.inspect(op.get_bind())  # nuevo en cada llamada: el inspector cachea lo reflejado


def _has_column(table: str, column: str) -> bool:
    return any(c["name"] == column for c in _inspector().get_columns(table))


def _has_index(table: str, name: str) -> bool:
    return any(i["name"] == name for i in _inspector().get_indexes(table))


def _add_column(table: str, column: sa.Column) -> None:
    if not _has_column(table, column.name):
        op.add_column(table, column)


def upgrade() -> None:
    # --- conversation -----------------------------------------------------------------------
    _add_column("conversation", sa.Column("external_contact_id", sa.String(64)))
    _add_column("conversation", sa.Column("last_message_at", sa.DateTime(timezone=True)))
    _add_column("conversation", sa.Column("last_inbound_at", sa.DateTime(timezone=True)))

    # Datos existentes: la actividad se reconstruye desde los mensajes (o desde el inicio).
    op.execute(
        """
        UPDATE conversation SET last_message_at = COALESCE(
            (SELECT MAX(COALESCE(m.sent_at, m.created_at)) FROM message m WHERE m.conversation_id = conversation.id),
            started_at
        ) WHERE last_message_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE conversation SET last_inbound_at = (
            SELECT MAX(COALESCE(m.sent_at, m.created_at)) FROM message m
            WHERE m.conversation_id = conversation.id AND m.direction = 'inbound'
        ) WHERE last_inbound_at IS NULL
        """
    )

    if not _has_index("conversation", "ix_conversation_last_message_at_id"):
        op.create_index("ix_conversation_last_message_at_id", "conversation", ["last_message_at", "id"])
    if not _has_index("conversation", "uq_conversation_open_contact"):
        op.create_index(
            "uq_conversation_open_contact",
            "conversation",
            ["channel", "external_contact_id"],
            unique=True,
            sqlite_where=OPEN_CONTACT_PREDICATE,
            postgresql_where=OPEN_CONTACT_PREDICATE,
        )

    # --- message ----------------------------------------------------------------------------
    if not _has_index("message", "uq_message_external_message_id"):
        op.create_index(
            "uq_message_external_message_id",
            "message",
            ["external_message_id"],
            unique=True,
            sqlite_where=EXTERNAL_ID_PREDICATE,
            postgresql_where=EXTERNAL_ID_PREDICATE,
        )
    # El cursor del historial ordena por (created_at, id): el índice nuevo reemplaza al anterior.
    if not _has_index("message", "ix_message_conversation_id_created_at_id"):
        op.create_index(
            "ix_message_conversation_id_created_at_id", "message", ["conversation_id", "created_at", "id"]
        )
    if _has_index("message", "ix_message_conversation_id_created_at"):
        op.drop_index("ix_message_conversation_id_created_at", table_name="message")

    # --- message_media ----------------------------------------------------------------------
    if "message_media" not in _inspector().get_table_names():
        op.create_table(
            "message_media",
            sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
            sa.Column("message_id", sa.Integer(), nullable=False),
            sa.Column("external_media_id", sa.String(255)),
            sa.Column("storage_key", sa.String(512)),
            sa.Column("mime_type", sa.String(100), nullable=False),
            sa.Column("file_name", sa.String(255)),
            sa.Column("file_size_bytes", sa.BigInteger()),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.ForeignKeyConstraint(["message_id"], ["message.id"], ondelete="RESTRICT"),
        )
    if not _has_index("message_media", "uq_message_media_message_id"):
        op.create_index("uq_message_media_message_id", "message_media", ["message_id"], unique=True)


def downgrade() -> None:
    op.drop_table("message_media")
    if not _has_index("message", "ix_message_conversation_id_created_at"):
        op.create_index("ix_message_conversation_id_created_at", "message", ["conversation_id", "created_at"])
    op.drop_index("ix_message_conversation_id_created_at_id", table_name="message")
    op.drop_index("uq_message_external_message_id", table_name="message")
    op.drop_index("uq_conversation_open_contact", table_name="conversation")
    op.drop_index("ix_conversation_last_message_at_id", table_name="conversation")
    with op.batch_alter_table("conversation") as batch:
        batch.drop_column("last_inbound_at")
        batch.drop_column("last_message_at")
        batch.drop_column("external_contact_id")
