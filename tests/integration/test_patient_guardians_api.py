"""Apoderados de pacientes (spec 27): asociación, consulta, parentesco, eliminación e integridad."""

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.patient_guardians.patient_guardian_constants import GuardianRelationship
from app.shared.database.base import Base
from tests.integration.all_models import import_all_models
from tests.integration.auth_helpers import bearer, make_user, token_for
from tests.integration.helpers import assert_error, make_patient, make_person, ok

PATIENTS = "/api/v1/patients"
PERSONS = "/api/v1/persons"


def guardians(patient_id: int) -> str:
    return f"{PATIENTS}/{patient_id}/guardians"


def associate(client, patient_id, person_id, relationship="mother", **extra):
    return client.post(guardians(patient_id), json={"person_id": person_id, "relationship": relationship, **extra})


def person_of(client, patient_id) -> int:
    return ok(client.get(f"{PATIENTS}/{patient_id}"))["person_id"]


def set_active(client, kind, identifier, active: bool) -> None:
    assert client.patch(f"/api/v1/{kind}/{identifier}/status", json={"is_active": active}).status_code == 200


def items(client, url, **params) -> list[dict]:
    return ok(client.get(url, params=params))["items"]


# --- asociar ---------------------------------------------------------------------------------------


def test_associate_an_existing_active_person_as_guardian_of_an_active_patient(client):
    patient, person = make_patient(client), make_person(client, "Rosa", "Quispe", document_type="DNI", document_number="777")
    response = associate(client, patient, person, "legal_guardian")
    result = ok(response, 201)
    assert response.json()["message"] == "Apoderado asociado correctamente"
    assert (result["patient_id"], result["person_id"], result["relationship"]) == (patient, person, "legal_guardian")
    assert result["id"] > 0 and result["created_at"] and result["updated_at"]
    assert (result["person"]["first_name"], result["person"]["document_number"]) == ("Rosa", "777")  # sale de `person`


@pytest.mark.parametrize("relationship", [member.value for member in GuardianRelationship])
def test_every_allowed_relationship_is_stored(client, relationship):
    patient, person = make_patient(client), make_person(client)
    created = ok(associate(client, patient, person, relationship), 201)
    assert ok(client.get(f"{guardians(patient)}/{created['id']}"))["relationship"] == relationship


def test_the_relationship_values_match_the_spec():
    assert {m.value for m in GuardianRelationship} == {
        "mother", "father", "brother", "sister", "grandfather", "grandmother", "uncle", "aunt",
        "husband", "wife", "son", "daughter", "legal_guardian", "other",
    }  # fmt: skip


def test_missing_patient_or_person_is_rejected(client):
    patient, person = make_patient(client), make_person(client)
    assert_error(associate(client, 999, person), 404)  # paciente en la ruta
    assert_error(associate(client, patient, 999), 422)  # persona en el cuerpo
    assert ok(client.get(guardians(patient)))["total"] == 0


def test_inactive_patient_or_person_is_rejected(client):
    patient, other_patient = make_patient(client), make_patient(client)
    person, inactive_person = make_person(client), make_person(client)
    set_active(client, "patients", other_patient, False)
    set_active(client, "persons", inactive_person, False)
    assert_error(associate(client, other_patient, person), 409)
    assert_error(associate(client, patient, inactive_person), 409)
    assert ok(client.get(guardians(patient)))["total"] == 0 and ok(client.get(guardians(other_patient)))["total"] == 0


def test_duplicate_association_is_rejected_whatever_the_relationship(client):
    patient, person = make_patient(client), make_person(client)
    assert associate(client, patient, person, "mother").status_code == 201
    assert_error(associate(client, patient, person, "mother"), 409)
    assert_error(associate(client, patient, person, "father"), 409)
    assert ok(client.get(guardians(patient)))["total"] == 1


@pytest.mark.parametrize(
    "payload",
    [{}, {"person_id": 1}, {"relationship": "mother"}, {"person_id": 0, "relationship": "mother"},
     {"person_id": "x", "relationship": "mother"}, {"person_id": 1, "relationship": None},
     {"person_id": 1, "relationship": ""}, {"person_id": 1, "relationship": "cousin"},
     {"person_id": 1, "relationship": "MOTHER"}, {"person_id": 1, "relationship": "madre"},
     {"person_id": 1, "relationship": "mother", "id": 5}, {"person_id": 1, "relationship": "mother", "patient_id": 1},
     {"person_id": 1, "relationship": "mother", "created_at": "2026-01-01T00:00:00Z"},
     {"person_id": 1, "relationship": "mother", "first_name": "Hack"}],
)  # fmt: skip
def test_invalid_payloads_are_rejected(client, payload):
    patient = make_patient(client)
    assert_error(client.post(guardians(patient), json=payload), 422)


def test_a_patient_may_have_no_guardians(client):
    patient = make_patient(client)
    result = ok(client.get(guardians(patient)))
    assert result["items"] == [] and result["total"] == 0


# --- muchos a muchos -------------------------------------------------------------------------------------


def test_a_patient_can_have_several_guardians_and_a_person_guard_several_patients(client):
    child_a, child_b = make_patient(client), make_patient(client)
    mother, uncle = make_person(client, "Marta", "Salas"), make_person(client, "Luis", "Rojas")
    associate(client, child_a, mother, "mother")
    associate(client, child_a, uncle, "uncle")
    associate(client, child_b, mother, "legal_guardian")  # distinto parentesco con otro paciente
    by_person = {g["person_id"]: g["relationship"] for g in items(client, guardians(child_a))}
    assert by_person == {mother: "mother", uncle: "uncle"}
    patients = items(client, f"{PERSONS}/{mother}/patients")
    assert {(p["patient_id"], p["relationship"]) for p in patients} == {(child_a, "mother"), (child_b, "legal_guardian")}


def test_a_person_can_be_patient_and_guardian_at_the_same_time(client):
    adult_patient, child = make_patient(client), make_patient(client)
    adult_person = person_of(client, adult_patient)
    assert associate(client, child, adult_person, "father").status_code == 201
    listed = items(client, f"{PERSONS}/{adult_person}/patients")
    assert [p["patient_id"] for p in listed] == [child]
    assert ok(client.get(f"{PATIENTS}/{adult_patient}"))["person_id"] == adult_person  # sigue siendo paciente


# --- consultar y listar ---------------------------------------------------------------------------------


def test_get_one_guardian_and_not_found_cases(client):
    patient, other_patient = make_patient(client), make_patient(client)
    person = make_person(client)
    guardian = ok(associate(client, patient, person), 201)["id"]
    assert ok(client.get(f"{guardians(patient)}/{guardian}"))["person_id"] == person
    assert_error(client.get(f"{guardians(patient)}/999"), 404)
    assert_error(client.get(f"{guardians(other_patient)}/{guardian}"), 404)  # pertenece a otro paciente
    assert_error(client.get(f"{guardians(999)}/{guardian}"), 404)
    for bad in ("0", "x"):
        assert_error(client.get(f"{guardians(patient)}/{bad}"), 422)


def test_listing_filters_sorts_and_paginates(client):
    patient = make_patient(client)
    ana = make_person(client, "Ana", "Zúñiga", document_type="DNI", document_number="111")
    beto = make_person(client, "Beto", "Alva", document_type="DNI", document_number="222")
    carla = make_person(client, "Carla", "Medina", document_type="DNI", document_number="333")
    associate(client, patient, ana, "sister")
    associate(client, patient, beto, "aunt")
    associate(client, patient, carla, "mother")
    set_active(client, "persons", carla, False)
    url = guardians(patient)

    def names(**params):
        return [g["person"]["first_name"] for g in items(client, url, **params)]

    assert names() == ["Ana", "Beto", "Carla"]
    assert names(name="alva") == ["Beto"] and names(name=" ana ") == ["Ana"]
    assert names(document_number=" 33 3") == ["Carla"] and names(document_number="33") == []
    assert names(is_active=False) == ["Carla"] and names(is_active=True) == ["Ana", "Beto"]
    assert names(sort_by="last_name") == ["Beto", "Carla", "Ana"]
    assert names(sort_by="relationship", order="desc") == ["Ana", "Carla", "Beto"]  # sister > mother > aunt
    assert names(page=2, page_size=2) == ["Carla"]
    assert ok(client.get(url, params={"page_size": 2}))["total"] == 3
    for params in ({"sort_by": "person_id"}, {"order": "up"}, {"page": 0}, {"is_active": "x"}):
        assert_error(client.get(url, params=params), 422)
    assert_error(client.get(guardians(999)), 404)


def test_patients_of_a_guardian_show_relationship_and_state_without_clinical_notes(client):
    patient = ok(client.post(PATIENTS, json={"person_id": make_person(client, "Pedro", "Soto"), "notes": "dato clínico"}), 201)
    person = make_person(client, "Tutor", "Legal")
    inactive_patient = make_patient(client)
    associate(client, patient["id"], person, "son")
    associate(client, inactive_patient, person, "daughter")
    set_active(client, "patients", inactive_patient, False)
    url = f"{PERSONS}/{person}/patients"
    listed = items(client, url)
    assert [(p["relationship"], p["patient"]["is_active"]) for p in listed] == [("son", True), ("daughter", False)]
    assert listed[0]["patient"]["person"]["first_name"] == "Pedro"
    assert "notes" not in listed[0]["patient"] and "dato clínico" not in str(listed)
    assert [p["patient_id"] for p in items(client, url, is_active=False)] == [inactive_patient]
    assert [p["patient"]["person"]["last_name"] for p in items(client, url, sort_by="last_name")][0] != ""
    assert ok(client.get(url, params={"page_size": 1}))["total"] == 2
    assert_error(client.get(f"{PERSONS}/999/patients"), 404)
    assert items(client, f"{PERSONS}/{make_person(client)}/patients") == []  # persona sin pacientes a cargo


# --- actualizar ----------------------------------------------------------------------------------------------


def test_update_the_relationship_only(client):
    patient, person = make_patient(client), make_person(client, "Rosa", "Quispe")
    guardian = ok(associate(client, patient, person, "mother"), 201)
    url = f"{guardians(patient)}/{guardian['id']}"
    updated = ok(client.patch(url, json={"relationship": "legal_guardian"}))
    assert updated["relationship"] == "legal_guardian" and updated["person"]["first_name"] == "Rosa"
    assert (updated["id"], updated["patient_id"], updated["person_id"]) == (guardian["id"], patient, person)
    assert ok(client.get(url))["relationship"] == "legal_guardian"


@pytest.mark.parametrize(
    "payload",
    [{}, {"relationship": None}, {"relationship": "cousin"}, {"person_id": 2}, {"patient_id": 2}, {"id": 9},
     {"created_at": "2026-01-01T00:00:00Z"}, {"updated_at": "x"}, {"relationship": "mother", "person_id": 2}],
)
def test_update_rejects_invalid_or_non_editable_fields(client, payload):
    patient, person = make_patient(client), make_person(client)
    guardian = ok(associate(client, patient, person, "father"), 201)["id"]
    url = f"{guardians(patient)}/{guardian}"
    assert_error(client.patch(url, json=payload), 422)
    assert ok(client.get(url))["relationship"] == "father"


def test_update_of_a_missing_association_is_404(client):
    patient = make_patient(client)
    assert_error(client.patch(f"{guardians(patient)}/999", json={"relationship": "mother"}), 404)
    assert_error(client.patch(f"{guardians(999)}/1", json={"relationship": "mother"}), 404)


# --- eliminar ---------------------------------------------------------------------------------------------------


def test_delete_removes_only_the_association(client, session_factory):
    child_a, child_b = make_patient(client), make_patient(client)
    mother = make_person(client)
    first = ok(associate(client, child_a, mother, "mother"), 201)["id"]
    associate(client, child_b, mother, "mother")
    with session_factory() as session:
        persons_before = session.execute(text("SELECT COUNT(*) FROM person")).scalar()
        patients_before = session.execute(text("SELECT COUNT(*) FROM patient")).scalar()
    removed = ok(client.delete(f"{guardians(child_a)}/{first}"))
    assert removed["id"] == first
    assert_error(client.get(f"{guardians(child_a)}/{first}"), 404)
    assert_error(client.delete(f"{guardians(child_a)}/{first}"), 404)  # ya no existe
    assert ok(client.get(f"{PERSONS}/{mother}"))["id"] == mother and ok(client.get(f"{PATIENTS}/{child_a}"))["id"] == child_a
    assert [p["patient_id"] for p in items(client, f"{PERSONS}/{mother}/patients")] == [child_b]  # la otra se conserva
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM person")).scalar() == persons_before
        assert session.execute(text("SELECT COUNT(*) FROM patient")).scalar() == patients_before
    assert associate(client, child_a, mother, "father").status_code == 201  # puede volver a asociarse


def test_delete_of_a_foreign_or_missing_association_is_404(client):
    patient, other = make_patient(client), make_patient(client)
    guardian = ok(associate(client, patient, make_person(client)), 201)["id"]
    assert_error(client.delete(f"{guardians(other)}/{guardian}"), 404)
    assert_error(client.delete(f"{guardians(999)}/{guardian}"), 404)
    assert ok(client.get(f"{guardians(patient)}/{guardian}"))["id"] == guardian


# --- historial y privacidad ------------------------------------------------------------------------------------------


def test_associations_are_kept_when_the_person_or_the_patient_is_deactivated(client):
    patient, person = make_patient(client), make_person(client)
    guardian = ok(associate(client, patient, person, "aunt"), 201)["id"]
    set_active(client, "persons", person, False)
    set_active(client, "patients", patient, False)
    found = ok(client.get(f"{guardians(patient)}/{guardian}"))
    assert found["person"]["is_active"] is False and found["relationship"] == "aunt"
    listed = items(client, f"{PERSONS}/{person}/patients")
    assert [(p["patient_id"], p["patient"]["is_active"]) for p in listed] == [(patient, False)]
    assert ok(client.patch(f"{guardians(patient)}/{guardian}", json={"relationship": "other"}))["relationship"] == "other"


def test_personal_data_is_not_duplicated_and_nothing_is_created_automatically(client, session_factory):
    patient, person = make_patient(client), make_person(client, "Rosa", "Quispe", email="rosa@correo.com", phone="999888777")
    with session_factory() as session:
        counts = [session.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t in ("person", "patient")]
    ok(associate(client, patient, person), 201)
    with session_factory() as session:  # no se crean personas ni pacientes
        assert counts == [session.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t in ("person", "patient")]
    columns = {c.name for c in Base.metadata.tables["patient_guardian"].columns}
    assert columns == {"id", "patient_id", "person_id", "relationship", "created_at", "updated_at"}
    # Los cambios en `person` se reflejan sin tocar la asociación (única fuente de los datos personales).
    client.patch(f"{PERSONS}/{person}", json={"first_name": "Rosario"})
    assert items(client, guardians(patient))[0]["person"]["first_name"] == "Rosario"


# --- integridad en la base de datos -----------------------------------------------------------------------------------


@pytest.fixture
def raw_db():
    """SQLite con claves foráneas activas (no sustituye una prueba en PostgreSQL)."""
    engine = create_engine("sqlite+pysqlite://")

    @event.listens_for(engine, "connect")
    def _foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    import_all_models()
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.execute(text("INSERT INTO person (first_name, last_name) VALUES ('A', 'A'), ('B', 'B'), ('C', 'C')"))
        session.execute(text("INSERT INTO patient (person_id) VALUES (1), (2)"))
        session.commit()
        yield session
    engine.dispose()


def run(db, sql):
    db.execute(text(sql))
    db.flush()


def test_database_enforces_uniqueness_and_integrity(raw_db):
    run(raw_db, "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (1, 3, 'mother')")
    with pytest.raises(IntegrityError):  # misma pareja
        run(raw_db, "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (1, 3, 'father')")
    raw_db.rollback()
    run(raw_db, "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (1, 3, 'mother')")
    run(raw_db, "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (2, 3, 'mother')")  # otro paciente
    run(raw_db, "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (1, 2, 'uncle')")  # otro apoderado
    for statement in (
        "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (999, 3, 'mother')",  # paciente inexistente
        "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (2, 999, 'mother')",  # persona inexistente
        "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (2, 1, 'cousin')",  # parentesco no permitido
        "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (2, 1, NULL)",
        "DELETE FROM person WHERE id=3",  # RESTRICT: no se borra una persona con asociaciones
        "DELETE FROM patient WHERE id=1",
    ):
        raw_db.rollback()
        run(raw_db, "INSERT INTO patient_guardian (patient_id, person_id, relationship) VALUES (1, 3, 'mother')")
        with pytest.raises(IntegrityError):
            run(raw_db, statement)


# --- seguridad ------------------------------------------------------------------------------------------------------------


def test_endpoints_require_jwt_and_their_own_permissions(anon_client, session_factory):
    base = guardians(1)
    assert_error(anon_client.get(base), 401)
    assert_error(anon_client.get(f"{PERSONS}/1/patients"), 401)
    reader = make_user(session_factory, ["patient_guardian.read"])
    headers = bearer(token_for(anon_client, reader["email"], reader["password"]))
    assert anon_client.get(f"{PERSONS}/999/patients", headers=headers).status_code == 404  # autorizado: la persona no existe
    assert_error(anon_client.post(base, json={"person_id": 1, "relationship": "mother"}, headers=headers), 403)
    assert_error(anon_client.patch(f"{base}/1", json={"relationship": "mother"}, headers=headers), 403)
    assert_error(anon_client.delete(f"{base}/1", headers=headers), 403)
