"""Integridad del esquema de la spec 00 (SQLite con FK activadas; no sustituye una prueba en PostgreSQL)."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.appointments.models import appointment_detail_model, appointment_model  # noqa: F401
from app.modules.clinics.models import clinic_model  # noqa: F401
from app.modules.conversations.models import (  # noqa: F401
    conversation_assignment_model,
    conversation_model,
    message_model,
)
from app.modules.patients.models import patient_model, patient_special_condition_model  # noqa: F401
from app.modules.permissions.models import permission_model  # noqa: F401
from app.modules.persons.models import person_model  # noqa: F401
from app.modules.procedures.models import procedure_model  # noqa: F401
from app.modules.roles.models import role_model, role_permission_model  # noqa: F401
from app.modules.schedules.models import (  # noqa: F401
    clinic_schedule_model,
    schedule_exception_model,
    schedule_override_model,
    staff_schedule_model,
)
from app.modules.special_conditions.models import special_condition_model  # noqa: F401
from app.modules.specialties.models import specialty_model  # noqa: F401
from app.modules.staff_members.models import (  # noqa: F401
    staff_member_model,
    staff_role_model,
    staff_specialty_model,
)
from app.shared.database.base import Base

T1 = datetime(2026, 1, 1, 9, tzinfo=timezone.utc)
T2 = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)

EXPECTED_TABLES = {
    "person", "patient", "staff_member", "role", "permission", "staff_role", "role_permission",
    "special_condition", "patient_special_condition", "specialty", "staff_specialty", "clinic",
    "procedure", "appointment", "appointment_detail", "clinic_schedule", "staff_schedule",
    "schedule_exception", "schedule_override", "conversation", "message",
    "conversation_assignment",
    "message_media",  # spec 25/26: adjuntos de WhatsApp (migración 0005)
    "patient_guardian",  # spec 27: apoderados de pacientes (migración 0006)
    "conversation_agent_context",  # spec 30: estado del agente por conversación (migración 0010)
    "agent_job",  # spec 29: cola de trabajos del agente (migración 0009)
    "appointment_reminder",  # spec 28: recordatorios y cola de envíos (migración 0008)
}  # fmt: skip


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.execute(
            text(
                "INSERT INTO person (document_type, document_number, first_name, last_name) "
                "VALUES ('DNI', '1', 'Ana', 'Pérez'), ('DNI', '2', 'Luis', 'Gómez')"
            )
        )
        session.execute(text("INSERT INTO clinic (name, address) VALUES ('Clínica', 'Av. Principal 123')"))
        session.execute(text("INSERT INTO patient (person_id) VALUES (1)"))
        session.execute(text("INSERT INTO staff_member (person_id) VALUES (2)"))
        session.commit()
        yield session
    engine.dispose()


def run(db: Session, sql: str, **params):
    db.execute(text(sql), params)
    db.flush()


def test_all_expected_entities_exist():
    assert set(Base.metadata.tables) == EXPECTED_TABLES


@pytest.mark.parametrize(
    ("table", "columns"),
    [
        ("staff_role", ["staff_member_id", "role_id"]),
        ("role_permission", ["role_id", "permission_id"]),
        ("patient_special_condition", ["patient_id", "special_condition_id"]),
        ("staff_specialty", ["staff_member_id", "specialty_id"]),
    ],
)
def test_join_tables_use_composite_primary_keys(table, columns):
    pk = [c.name for c in Base.metadata.tables[table].primary_key.columns]
    assert pk == columns


def test_defaults_are_applied(db):
    assert db.execute(text("SELECT is_active FROM person WHERE id=1")).scalar() == 1
    assert db.execute(text("SELECT time_zone FROM clinic")).scalar() == "America/Lima"
    assert db.execute(text("SELECT employment_status FROM staff_member")).scalar() == "active"
    assert db.execute(text("SELECT allows_reminders FROM patient")).scalar() == 1
    assert db.execute(text("SELECT created_at FROM person WHERE id=1")).scalar() is not None


def test_document_is_unique_per_type(db):
    with pytest.raises(IntegrityError):
        run(db, "INSERT INTO person (document_type, document_number, first_name, last_name) "
                "VALUES ('DNI', '1', 'X', 'Y')")  # fmt: skip


def test_same_number_other_type_is_allowed(db):
    run(db, "INSERT INTO person (document_type, document_number, first_name, last_name) "
            "VALUES ('CE', '1', 'X', 'Y')")  # fmt: skip


@pytest.mark.parametrize(("table", "person_id"), [("patient", 1), ("staff_member", 2)])
def test_profile_person_is_unique(db, table, person_id):
    with pytest.raises(IntegrityError):
        run(db, f"INSERT INTO {table} (person_id) VALUES ({person_id})")


def test_foreign_key_rejects_missing_reference(db):
    with pytest.raises(IntegrityError):
        run(db, "INSERT INTO patient (person_id) VALUES (999)")


def test_restrict_prevents_deleting_referenced_person(db):
    with pytest.raises(IntegrityError):
        run(db, "DELETE FROM person WHERE id=1")


def test_composite_pk_rejects_duplicate_assignment(db):
    run(db, "INSERT INTO role (name) VALUES ('admin')")
    run(db, "INSERT INTO staff_role (staff_member_id, role_id) VALUES (1, 1)")
    with pytest.raises(IntegrityError):
        run(db, "INSERT INTO staff_role (staff_member_id, role_id) VALUES (1, 1)")


def test_role_name_is_unique(db):
    run(db, "INSERT INTO role (name) VALUES ('admin')")
    with pytest.raises(IntegrityError):
        run(db, "INSERT INTO role (name) VALUES ('admin')")


def test_appointment_requires_valid_interval(db):
    sql = ("INSERT INTO appointment (patient_id, staff_member_id, starts_at, ends_at, status) "
           "VALUES (1, 1, :s, :e, 'pending')")  # fmt: skip
    run(db, sql, s=T1, e=T2)
    with pytest.raises(IntegrityError):
        run(db, sql, s=T2, e=T2)


@pytest.mark.parametrize("table", ["schedule_exception", "schedule_override"])
def test_exactly_one_owner_is_required(db, table):
    extra = ", exception_type" if table == "schedule_exception" else ""
    vals = ", 'holiday'" if table == "schedule_exception" else ""
    insert = f"INSERT INTO {table} (clinic_id, staff_member_id, starts_at, ends_at{extra}) VALUES (:c, :s, :a, :b{vals})"
    run(db, insert, c=1, s=None, a=T1, b=T2)
    run(db, insert, c=None, s=1, a=T1, b=T2)
    for clinic_id, staff_id in ((None, None), (1, 1)):
        with pytest.raises(IntegrityError):
            run(db, insert, c=clinic_id, s=staff_id, a=T1, b=T2)


def test_numeric_checks_on_procedure_and_detail(db):
    proc = "INSERT INTO procedure (name, base_price, base_duration_minutes) VALUES ('P', :p, :d)"
    run(db, proc, p=10, d=30)
    for price, duration in ((-1, 30), (10, 0)):
        with pytest.raises(IntegrityError):
            run(db, proc, p=price, d=duration)


def test_message_direction_and_sender_are_controlled(db):
    run(db, "INSERT INTO conversation (person_id, channel, status) VALUES (1, 'whatsapp', 'open')")
    sql = ("INSERT INTO message (conversation_id, direction, sender_type, content, delivery_status) "
           "VALUES (1, :d, :s, 'hola', 'sent')")  # fmt: skip
    run(db, sql, d="inbound", s="person")
    for direction, sender in (("sideways", "person"), ("inbound", "robot")):
        with pytest.raises(IntegrityError):
            run(db, sql, d=direction, s=sender)


def test_person_document_is_optional_but_both_or_none(db):
    run(db, "INSERT INTO person (first_name, last_name) VALUES ('Sin', 'Documento')")
    run(db, "INSERT INTO person (first_name, last_name) VALUES ('Otra', 'Persona')")  # NULLs no chocan
    for doc_type, number in (("DNI", None), (None, "999")):
        with pytest.raises(IntegrityError):
            run(db, "INSERT INTO person (document_type, document_number, first_name, last_name) "
                    f"VALUES ({doc_type and repr(doc_type)}, {number and repr(number)}, 'X', 'Y')".replace("None", "NULL"))  # fmt: skip


@pytest.mark.parametrize(
    ("table", "column"),
    [("clinic", "name"), ("patient", "patient_number"), ("staff_member", "employee_number")],
)
def test_new_unique_columns(db, table, column):
    if table == "clinic":
        run(db, "INSERT INTO clinic (name, address) VALUES ('Otra', 'x')")
        with pytest.raises(IntegrityError):
            run(db, "INSERT INTO clinic (name, address) VALUES ('Otra', 'y')")
        return
    run(db, "INSERT INTO person (first_name, last_name) VALUES ('A', 'B'), ('C', 'D')")
    run(db, f"INSERT INTO {table} (person_id, {column}) VALUES (3, 'X-1')")
    with pytest.raises(IntegrityError):
        run(db, f"INSERT INTO {table} (person_id, {column}) VALUES (4, 'X-1')")


def test_status_and_audit_defaults_on_extended_tables(db):
    for table in ("patient", "staff_member", "clinic"):
        assert db.execute(text(f"SELECT is_active, created_at FROM {table}")).first()[0] == 1
