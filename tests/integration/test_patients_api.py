import pytest
from sqlalchemy import text

URL = "/api/v1/patients"
PERSONS = "/api/v1/persons"


def make_person(client, first_name="Ana", last_name="Pérez", **extra):
    response = client.post(PERSONS, json={"first_name": first_name, "last_name": last_name, **extra})
    return response.json()["data"]["result"]["id"]


def create(client, person_id, **extra):
    return client.post(URL, json={"person_id": person_id, **extra})


def assert_error(response, code):
    body = response.json()
    assert response.status_code == code
    assert body["error"] is True and body["code"] == code
    assert body["data"]["result"] is None
    return body


def test_register_patient_from_existing_active_person(client):
    person_id = make_person(client, document_type="DNI", document_number="111")
    response = create(client, person_id, patient_number=" hc-001 ", notes="Prefiere la mañana")
    result = response.json()["data"]["result"]
    assert response.status_code == 201 and response.json()["code"] == 201
    assert result["person_id"] == person_id
    assert result["patient_number"] == "HC-001"
    assert result["notes"] == "Prefiere la mañana"
    assert result["is_active"] is True
    assert result["created_at"] and result["updated_at"]
    assert result["person"]["first_name"] == "Ana"
    assert result["person"]["document_number"] == "111"


def test_optional_fields_can_be_omitted(client):
    result = create(client, make_person(client)).json()["data"]["result"]
    assert result["patient_number"] is None and result["notes"] is None


def test_person_must_exist(client):
    body = assert_error(create(client, 999), 422)
    assert body["message"] == "La persona indicada no existe"


def test_person_must_be_active(client):
    person_id = make_person(client)
    client.patch(f"{PERSONS}/{person_id}/status", json={"is_active": False})
    assert_error(create(client, person_id), 409)


def test_second_patient_for_same_person_is_rejected(client):
    person_id = make_person(client)
    assert create(client, person_id).status_code == 201
    body = assert_error(create(client, person_id), 409)
    assert "ya tiene" in body["message"]


def test_patient_number_must_be_unique(client):
    first, second = make_person(client), make_person(client, "Luis", "Gómez")
    create(client, first, patient_number="HC-1")
    assert_error(create(client, second, patient_number="hc-1"), 409)
    assert create(client, second, patient_number="HC-2").status_code == 201


@pytest.mark.parametrize(
    "payload",
    [{}, {"person_id": 0}, {"person_id": -1}, {"person_id": "x"}, {"person_id": 1, "patient_number": ""},
     {"person_id": 1, "patient_number": "a b"}, {"person_id": 1, "notes": "x" * 1001},
     {"person_id": 1, "id": 5}, {"person_id": 1, "is_active": False}, {"person_id": 1, "created_at": "x"},
     {"person_id": 1, "person": {"first_name": "Hack"}}, {"person_id": 1, "first_name": "Hack"}],
)  # fmt: skip
def test_create_rejects_invalid_payload(client, payload):
    make_person(client)
    assert_error(client.post(URL, json=payload), 422)


def test_creating_patient_does_not_duplicate_or_change_person(client, session_factory):
    person_id = make_person(client, first_name="Ana")
    create(client, person_id)
    assert client.get(f"{PERSONS}/{person_id}").json()["data"]["result"]["first_name"] == "Ana"
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM person")).scalar() == 1
        assert session.execute(text("SELECT COUNT(*) FROM patient")).scalar() == 1


def test_get_and_not_found(client):
    person_id = make_person(client)
    create(client, person_id)
    assert client.get(f"{URL}/1").json()["data"]["result"]["person"]["id"] == person_id
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.get(f"{URL}/0"), 422)


def test_update_patient_specific_fields(client):
    person_id = make_person(client)
    create(client, person_id, patient_number="HC-1", notes="a")
    only_notes = client.patch(f"{URL}/1", json={"notes": "b"}).json()["data"]["result"]
    assert (only_notes["patient_number"], only_notes["notes"]) == ("HC-1", "b")
    cleared = client.patch(f"{URL}/1", json={"notes": None, "patient_number": None}).json()["data"]["result"]
    assert cleared["notes"] is None and cleared["patient_number"] is None
    assert cleared["person_id"] == person_id


def test_update_patient_number_conflict_and_own_value(client):
    a, b = make_person(client), make_person(client, "Luis", "Gómez")
    create(client, a, patient_number="HC-1")
    create(client, b, patient_number="HC-2")
    assert_error(client.patch(f"{URL}/2", json={"patient_number": "hc-1"}), 409)
    assert client.patch(f"{URL}/1", json={"patient_number": "HC-1"}).status_code == 200


@pytest.mark.parametrize(
    "payload", [{}, {"person_id": 2}, {"id": 3}, {"is_active": False}, {"patient_number": "a b"}, {"first_name": "X"}]
)
def test_update_rejects_invalid_payload(client, payload):
    create(client, make_person(client))
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_update_not_found(client):
    assert_error(client.patch(f"{URL}/999", json={"notes": "x"}), 404)


def test_deactivation_keeps_record_and_person_active(client):
    person_id = make_person(client)
    create(client, person_id)
    off = client.patch(f"{URL}/1/status", json={"is_active": False}).json()
    assert off["data"]["result"]["is_active"] is False
    assert client.get(f"{URL}/1").json()["data"]["result"]["is_active"] is False  # sigue consultable
    assert client.get(f"{PERSONS}/{person_id}").json()["data"]["result"]["is_active"] is True
    assert client.get(URL, params={"is_active": False}).json()["data"]["result"]["total"] == 1
    assert client.get(URL, params={"is_active": True}).json()["data"]["result"]["total"] == 0


def test_status_validation(client):
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)
    create(client, make_person(client))
    for value in ("false", 1, None):
        assert_error(client.patch(f"{URL}/1/status", json={"is_active": value}), 422)


def test_deactivating_person_does_not_change_existing_patient(client):
    person_id = make_person(client)
    create(client, person_id)
    client.patch(f"{PERSONS}/{person_id}/status", json={"is_active": False})
    result = client.get(f"{URL}/1").json()["data"]["result"]
    assert result["is_active"] is True and result["person"]["is_active"] is False


def test_list_search_by_person_data_and_filters(client):
    people = [
        make_person(client, "Ana", "Pérez", document_type="DNI", document_number="111"),
        make_person(client, "Luis", "Gómez", document_type="DNI", document_number="222"),
        make_person(client, "Ana María", "Rojas"),
    ]
    create(client, people[0], patient_number="HC-1")
    create(client, people[1], patient_number="HC-2")
    create(client, people[2])

    def names(**params):
        data = client.get(URL, params=params).json()["data"]["result"]
        return [p["person"]["first_name"] for p in data["items"]]

    assert names(name="ana") == ["Ana", "Ana María"]
    assert names(name="gómez") == ["Luis"]
    assert names(document_number=" 22 2") == ["Luis"]
    assert names(document_number="22") == []
    assert names(patient_number="hc-1") == ["Ana"]
    assert names(sort_by="last_name") == ["Luis", "Ana", "Ana María"]
    assert names(sort_by="last_name", order="desc", page_size=2) == ["Ana María", "Ana"]
    assert client.get(URL, params={"page": 2, "page_size": 2}).json()["data"]["result"]["total"] == 3


@pytest.mark.parametrize("params", [{"page": 0}, {"sort_by": "notes"}, {"order": "up"}, {"is_active": "x"}])
def test_list_rejects_invalid_query(client, params):
    assert_error(client.get(URL, params=params), 422)
