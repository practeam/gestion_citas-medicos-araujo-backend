"""Restricciones de la base de datos del módulo de mensajería y migración 0005 (spec 25)."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from tests.integration.helpers import assert_error, make_conversation, make_person, ok

ROOT = Path(__file__).resolve().parents[2]


def run(session, sql: str, **params):
    session.execute(text(sql), params)
    session.flush()


@pytest.fixture
def db(client, session_factory):
    person_id = make_person(client)
    with session_factory() as session:
        yield session, person_id
        session.rollback()


NEW_CONVERSATION = (
    "INSERT INTO conversation (person_id, channel, status, external_contact_id) VALUES (:p, 'whatsapp', :s, :c)"
)
NEW_MESSAGE = (
    "INSERT INTO message (conversation_id, direction, sender_type, content, delivery_status, external_message_id) "
    "VALUES (:c, 'inbound', 'person', 'x', 'received', :w)"
)


def test_only_one_open_conversation_per_contact_and_channel(db):
    session, person_id = db
    run(session, NEW_CONVERSATION, p=person_id, s="open", c="51987654321")
    with pytest.raises(IntegrityError):
        run(session, NEW_CONVERSATION, p=person_id, s="open", c="51987654321")


def test_closed_conversations_and_unknown_contacts_do_not_collide(db):
    session, person_id = db
    run(session, NEW_CONVERSATION, p=person_id, s="closed", c="51987654321")
    run(session, NEW_CONVERSATION, p=person_id, s="closed", c="51987654321")
    run(session, NEW_CONVERSATION, p=person_id, s="open", c="51987654321")  # la abierta no choca con las cerradas
    run(session, NEW_CONVERSATION, p=person_id, s="open", c=None)
    run(session, NEW_CONVERSATION, p=person_id, s="open", c=None)  # sin identificador externo: sin restricción


def test_external_message_id_is_unique_globally_but_optional(db):
    session, person_id = db
    run(session, NEW_CONVERSATION, p=person_id, s="open", c="1")
    run(session, "INSERT INTO conversation (person_id, channel, status) VALUES (:p, 'whatsapp', 'closed')", p=person_id)
    run(session, NEW_MESSAGE, c=1, w="wamid.1")
    with pytest.raises(IntegrityError):
        run(session, NEW_MESSAGE, c=2, w="wamid.1")  # otra conversación: mismo wamid
    session.rollback()


def test_messages_without_external_id_can_repeat(db):
    session, person_id = db
    run(session, NEW_CONVERSATION, p=person_id, s="open", c=None)
    run(session, NEW_MESSAGE, c=1, w=None)
    run(session, NEW_MESSAGE, c=1, w=None)


def test_a_message_has_at_most_one_media_and_it_needs_an_existing_message(db):
    session, person_id = db
    run(session, NEW_CONVERSATION, p=person_id, s="open", c=None)
    run(session, NEW_MESSAGE, c=1, w=None)
    insert = "INSERT INTO message_media (message_id, mime_type) VALUES (:m, 'image/jpeg')"
    run(session, insert, m=1)
    with pytest.raises(IntegrityError):
        run(session, insert, m=1)
    session.rollback()


def test_media_requires_an_existing_message(client, session_factory):
    with session_factory() as session:
        session.execute(text("PRAGMA foreign_keys=ON"))
        with pytest.raises(IntegrityError):
            run(session, "INSERT INTO message_media (message_id, mime_type) VALUES (999, 'image/jpeg')")
        session.rollback()


def test_message_media_has_only_the_agreed_columns(client, session_factory):
    with session_factory() as session:
        columns = {row[1] for row in session.execute(text("PRAGMA table_info(message_media)")).all()}
    assert columns == {"id", "message_id", "external_media_id", "storage_key", "mime_type", "file_name",
                       "file_size_bytes", "created_at", "updated_at"}  # fmt: skip


def test_no_binary_or_secret_columns_exist_in_the_messaging_tables(client, session_factory):
    forbidden = ("blob", "token", "secret", "password", "url", "binary", "content_bytes")
    with session_factory() as session:
        for table in ("conversation", "message", "message_media", "conversation_assignment"):
            for _, name, kind, *_ in session.execute(text(f"PRAGMA table_info({table})")).all():
                assert not any(word in name.lower() for word in forbidden), (table, name)
                assert "BLOB" not in kind.upper(), (table, name)


# --- creación manual de conversaciones ---------------------------------------------------------------------------------------


def test_a_manually_created_conversation_inherits_the_contact_id_from_the_person_phone(client):
    person_id = make_person(client, phone="+51 987-654-321")
    created = ok(client.post("/api/v1/conversations", json={"person_id": person_id, "channel": "whatsapp"}), 201)
    assert created["external_contact_id"] == "51987654321" and created["last_message_at"] is not None


def test_a_second_open_conversation_for_the_same_contact_is_a_conflict(client):
    person_id = make_person(client, phone="+51987654321")
    body = {"person_id": person_id, "channel": "whatsapp"}
    ok(client.post("/api/v1/conversations", json=body), 201)
    assert_error(client.post("/api/v1/conversations", json=body), 409)


def test_reopening_a_conversation_when_the_contact_has_another_open_one_is_a_conflict(client):
    person_id = make_person(client, phone="+51987654321")
    body = {"person_id": person_id, "channel": "whatsapp"}
    first = ok(client.post("/api/v1/conversations", json=body), 201)["id"]
    ok(client.patch(f"/api/v1/conversations/{first}/status", json={"status": "closed"}))
    ok(client.post("/api/v1/conversations", json=body), 201)
    assert_error(client.patch(f"/api/v1/conversations/{first}/status", json={"status": "open"}), 409)


def test_a_person_without_phone_may_still_have_several_conversations(client):
    person_id = make_person(client)
    assert make_conversation(client, person_id) != make_conversation(client, person_id)


# --- migración 0005 ------------------------------------------------------------------------------------------------------------


def alembic_config(tmp_path) -> tuple[Config, str]:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    return config, url


def test_migration_is_idempotent_when_the_database_already_has_some_of_the_changes(tmp_path):
    """La BD pudo recibir campos fuera de Alembic: la migración solo agrega lo que falta."""
    config, url = alembic_config(tmp_path)
    command.upgrade(config, "0004")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE conversation ADD COLUMN external_contact_id VARCHAR(64)"))
        connection.execute(text("CREATE TABLE message_media (id INTEGER PRIMARY KEY, message_id INTEGER NOT NULL, "
                                "mime_type VARCHAR(100) NOT NULL, created_at DATETIME, updated_at DATETIME)"))  # fmt: skip

    command.upgrade(config, "head")

    inspector = inspect(engine)
    assert {"external_contact_id", "last_message_at", "last_inbound_at"} <= {
        c["name"] for c in inspector.get_columns("conversation")
    }
    assert {"uq_conversation_open_contact", "ix_conversation_last_message_at_id"} <= {
        i["name"] for i in inspector.get_indexes("conversation")
    }
    message_indexes = {i["name"] for i in inspector.get_indexes("message")}
    assert {"uq_message_external_message_id", "ix_message_conversation_id_created_at_id"} <= message_indexes
    assert "ix_message_conversation_id_created_at" not in message_indexes
    assert "uq_message_media_message_id" in {i["name"] for i in inspector.get_indexes("message_media")}
    engine.dispose()


def test_migration_backfills_activity_of_existing_conversations(tmp_path):
    config, url = alembic_config(tmp_path)
    command.upgrade(config, "0004")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO person (first_name, last_name) VALUES ('Ana', 'Pérez')"))
        connection.execute(text("INSERT INTO conversation (person_id, channel, status, started_at) "
                                "VALUES (1, 'whatsapp', 'open', '2026-01-01 08:00:00')"))  # fmt: skip
        connection.execute(text("INSERT INTO message (conversation_id, direction, sender_type, content, delivery_status, "
                                "sent_at, created_at) VALUES (1, 'inbound', 'person', 'hola', 'received', "
                                "'2026-01-02 09:00:00', '2026-01-02 09:00:01')"))  # fmt: skip
        connection.execute(text("INSERT INTO conversation (person_id, channel, status, started_at) "
                                "VALUES (1, 'whatsapp', 'open', '2026-01-03 08:00:00')"))  # fmt: skip

    command.upgrade(config, "head")

    with engine.connect() as connection:
        rows = connection.execute(text("SELECT id, last_message_at, last_inbound_at FROM conversation ORDER BY id")).all()
    assert rows[0][1].startswith("2026-01-02 09:00:00") and rows[0][2].startswith("2026-01-02 09:00:00")
    assert rows[1][1].startswith("2026-01-03 08:00:00") and rows[1][2] is None  # sin mensajes: usa started_at
    engine.dispose()


def test_downgrade_returns_to_the_previous_schema(tmp_path):
    config, url = alembic_config(tmp_path)
    command.upgrade(config, "head")
    command.downgrade(config, "0004")
    engine = create_engine(url)
    inspector = inspect(engine)
    assert "message_media" not in inspector.get_table_names()
    assert "external_contact_id" not in {c["name"] for c in inspector.get_columns("conversation")}
    assert "ix_message_conversation_id_created_at" in {i["name"] for i in inspector.get_indexes("message")}
    engine.dispose()
