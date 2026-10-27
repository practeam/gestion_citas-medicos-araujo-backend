import pytest
from sqlalchemy import inspect, text

from tests.integration.helpers import assert_error, make_condition, make_patient, ok


def url(patient_id, condition_id=None):
    base = f"/api/v1/patients/{patient_id}/special-conditions"
    return base if condition_id is None else f"{base}/{condition_id}"


def test_assign_valid_condition(client):
    patient_id, condition_id = make_patient(client), make_condition(client, "Alergia al látex")
    result = ok(client.put(url(patient_id, condition_id), json={"notes": "Informado en la admisión."}), 201)
    assert result["patient_id"] == patient_id
    assert result["notes"] == "Informado en la admisión."
    assert result["special_condition"]["name"] == "Alergia al látex"


def test_put_without_notes_assigns_with_null_notes(client):
    patient_id, condition_id = make_patient(client), make_condition(client)
    assert ok(client.put(url(patient_id, condition_id), json={}), 201)["notes"] is None


def test_put_is_idempotent_and_replaces_notes(client, session_factory):
    patient_id, condition_id = make_patient(client), make_condition(client)
    ok(client.put(url(patient_id, condition_id), json={"notes": "a"}), 201)
    again = ok(client.put(url(patient_id, condition_id), json={"notes": "b"}), 200)
    assert again["notes"] == "b"
    same = ok(client.put(url(patient_id, condition_id), json={"notes": "b"}), 200)
    assert same["notes"] == "b"
    cleared = ok(client.put(url(patient_id, condition_id), json={}), 200)
    assert cleared["notes"] is None
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM patient_special_condition")).scalar() == 1


def test_missing_patient_or_condition(client):
    patient_id, condition_id = make_patient(client), make_condition(client)
    assert_error(client.put(url(999, condition_id), json={}), 404)
    assert_error(client.put(url(patient_id, 999), json={}), 404)
    assert_error(client.get(url(999)), 404)
    assert_error(client.patch(url(patient_id, 999), json={"notes": "x"}), 404)
    assert_error(client.delete(url(999, condition_id)), 404)


@pytest.mark.parametrize("payload", [{"notes": "x" * 1001}, {"notes": 5}, {"extra": 1}, {"patient_id": 3}])
def test_put_rejects_invalid_payload(client, payload):
    patient_id, condition_id = make_patient(client), make_condition(client)
    assert_error(client.put(url(patient_id, condition_id), json=payload), 422)


def test_inactive_condition_policy(client):
    patient_id, condition_id = make_patient(client), make_condition(client, active=False)
    assert_error(client.put(url(patient_id, condition_id), json={}), 409)
    # Una relación existente conserva su historial y puede seguir editándose.
    other = make_condition(client)
    ok(client.put(url(patient_id, other), json={"notes": "a"}), 201)
    client.patch(f"/api/v1/special-conditions/{other}/status", json={"is_active": False})
    assert ok(client.put(url(patient_id, other), json={"notes": "b"}), 200)["notes"] == "b"
    assert ok(client.get(url(patient_id)))[0]["special_condition"]["is_active"] is False


def test_patch_updates_and_clears_only_notes(client):
    patient_id, condition_id = make_patient(client), make_condition(client)
    client.put(url(patient_id, condition_id), json={"notes": "a"})
    assert ok(client.patch(url(patient_id, condition_id), json={"notes": "b"}))["notes"] == "b"
    assert ok(client.patch(url(patient_id, condition_id), json={"notes": None}))["notes"] is None
    assert_error(client.patch(url(patient_id, condition_id), json={}), 422)
    assert_error(client.patch(url(patient_id, condition_id), json={"special_condition_id": 2}), 422)


def test_patch_requires_existing_relation(client):
    patient_id, condition_id = make_patient(client), make_condition(client)
    assert_error(client.patch(url(patient_id, condition_id), json={"notes": "x"}), 404)


def test_list_is_per_patient(client):
    p1, p2 = make_patient(client), make_patient(client)
    a, b = make_condition(client, "A"), make_condition(client, "B")
    client.put(url(p1, b), json={})
    client.put(url(p1, a), json={"notes": "n"})
    client.put(url(p2, a), json={})
    assert [r["special_condition"]["name"] for r in ok(client.get(url(p1)))] == ["A", "B"]
    assert [r["special_condition"]["name"] for r in ok(client.get(url(p2)))] == ["A"]
    assert ok(client.get(url(make_patient(client)))) == []


def test_catalog_listing_exposes_no_patient_data(client):
    patient_id, condition_id = make_patient(client), make_condition(client)
    client.put(url(patient_id, condition_id), json={"notes": "confidencial"})
    listing = client.get("/api/v1/special-conditions").text
    assert "confidencial" not in listing and "patient" not in listing


def test_remove_relation_keeps_patient_and_condition(client):
    patient_id, condition_id = make_patient(client), make_condition(client)
    client.put(url(patient_id, condition_id), json={})
    assert ok(client.delete(url(patient_id, condition_id)))["special_condition"]["id"] == condition_id
    assert ok(client.get(url(patient_id))) == []
    assert client.get(f"/api/v1/special-conditions/{condition_id}").status_code == 200
    assert client.get(f"/api/v1/patients/{patient_id}").status_code == 200
    assert_error(client.delete(url(patient_id, condition_id)), 404)


def test_table_has_no_extra_columns(session_factory):
    with session_factory() as session:
        columns = {c["name"] for c in inspect(session.bind).get_columns("patient_special_condition")}
    assert columns == {"patient_id", "special_condition_id", "notes"}
