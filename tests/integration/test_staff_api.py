import pytest
from sqlalchemy import text

URL = "/api/v1/staff"
PERSONS = "/api/v1/persons"


def make_person(client, first_name="Ana", last_name="Pérez", **extra):
    response = client.post(PERSONS, json={"first_name": first_name, "last_name": last_name, **extra})
    return response.json()["data"]["result"]["id"]


_emails = {"n": 0}


def create(client, person_id, **extra):
    """Crea personal con las credenciales obligatorias (correo único y contraseña) salvo que se indiquen."""
    _emails["n"] += 1
    body = {"person_id": person_id, "email": f"staff{_emails['n']}@clinica.com", "password": "clave-segura-1", **extra}
    return client.post(URL, json=body)


def assert_error(response, code):
    body = response.json()
    assert response.status_code == code
    assert body["error"] is True and body["code"] == code
    assert body["data"]["result"] is None
    return body


def test_register_staff_from_existing_active_person(client):
    person_id = make_person(client, document_type="DNI", document_number="111")
    response = create(client, person_id, employee_number=" emp-001 ", hire_date="2024-03-01")
    result = response.json()["data"]["result"]
    assert response.status_code == 201 and response.json()["code"] == 201
    assert result["person_id"] == person_id
    assert result["employee_number"] == "EMP-001"
    assert result["hire_date"] == "2024-03-01"
    assert result["is_active"] is True
    assert result["created_at"] and result["updated_at"]
    assert result["person"]["first_name"] == "Ana"
    assert result["person"]["document_number"] == "111"


def test_optional_fields_can_be_omitted(client):
    result = create(client, make_person(client)).json()["data"]["result"]
    assert result["employee_number"] is None and result["hire_date"] is None


def test_person_must_exist(client):
    body = assert_error(create(client, 999), 422)
    assert body["message"] == "La persona indicada no existe"


def test_person_must_be_active(client):
    person_id = make_person(client)
    client.patch(f"{PERSONS}/{person_id}/status", json={"is_active": False})
    assert_error(create(client, person_id), 409)


def test_second_staff_record_for_same_person_is_rejected(client):
    person_id = make_person(client)
    assert create(client, person_id).status_code == 201
    body = assert_error(create(client, person_id), 409)
    assert "ya tiene" in body["message"]


def test_employee_number_must_be_unique(client):
    first, second = make_person(client), make_person(client, "Luis", "Gómez")
    create(client, first, employee_number="EMP-1")
    assert_error(create(client, second, employee_number="emp-1"), 409)
    assert create(client, second, employee_number="EMP-2").status_code == 201


@pytest.mark.parametrize(
    "payload",
    [{}, {"person_id": 0}, {"person_id": -1}, {"person_id": "x"}, {"person_id": 1, "employee_number": ""},
     {"person_id": 1, "employee_number": "a b"}, {"person_id": 1, "hire_date": "no-es-fecha"}, {"person_id": 1, "hire_date": "2024-13-45"},
     {"person_id": 1, "id": 5}, {"person_id": 1, "is_active": False}, {"person_id": 1, "created_at": "x"},
     {"person_id": 1, "person": {"first_name": "Hack"}}, {"person_id": 1, "first_name": "Hack"}],
)  # fmt: skip
def test_create_rejects_invalid_payload(client, payload):
    make_person(client)
    body = {"email": "a@clinica.com", "password": "clave-segura-1", **payload}
    assert_error(client.post(URL, json=body), 422)


# --- correo y contraseña obligatorios al crear --------------------------------------------------


@pytest.mark.parametrize(
    "credentials",
    [{}, {"email": "a@clinica.com"}, {"password": "clave-segura-1"}, {"email": None, "password": "clave-segura-1"},
     {"email": "a@clinica.com", "password": None}, {"email": "no-es-correo", "password": "clave-segura-1"},
     {"email": "a@clinica.com", "password": "corta"}, {"email": "a@clinica.com", "password": ""},
     {"email": "a@clinica.com", "password": "x" * 129}],
)  # fmt: skip
def test_email_and_password_are_required_and_validated_on_create(client, credentials):
    person_id = make_person(client)
    assert_error(client.post(URL, json={"person_id": person_id, **credentials}), 422)


def test_create_stores_the_email_and_a_password_hash_without_exposing_them(client, session_factory):
    person_id = make_person(client)
    response = client.post(URL, json={"person_id": person_id, "email": "Doc@Clinica.com", "password": "clave-segura-1"})
    result = response.json()["data"]["result"]
    assert response.status_code == 201
    assert "clave-segura-1" not in response.text and "argon2" not in response.text
    assert "password_hash" not in result and "password_hash" not in result["person"]
    assert client.get(f"{PERSONS}/{person_id}").json()["data"]["result"]["email"].lower() == "doc@clinica.com"
    with session_factory() as session:
        stored = session.execute(text("SELECT password_hash FROM person WHERE id=:id"), {"id": person_id}).scalar()
    assert stored.startswith("$argon2id$") and "clave-segura-1" not in stored


def test_staff_email_must_be_unique_among_staff(client):
    a, b = make_person(client), make_person(client, "Luis", "Gómez")
    assert create(client, a, email="mismo@clinica.com").status_code == 201
    body = assert_error(create(client, b, email="MISMO@clinica.com"), 409)
    assert "correo" in body["message"]
    assert client.get(f"{PERSONS}/{b}").json()["data"]["result"]["email"] is None  # no se guardó nada


def test_failed_creation_does_not_change_the_person(client, session_factory):
    person_id = make_person(client, email="original@clinica.com")
    assert_error(client.post(URL, json={"person_id": person_id, "email": "otro@clinica.com", "password": "corta"}), 422)
    assert client.get(f"{PERSONS}/{person_id}").json()["data"]["result"]["email"] == "original@clinica.com"
    with session_factory() as session:
        assert session.execute(text("SELECT password_hash FROM person")).scalar() is None


# --- contraseña opcional al editar ----------------------------------------------------------------


def test_password_can_be_changed_and_is_optional_on_update(client, session_factory):
    from app.modules.auth.services.password_service import verify_password

    person_id = make_person(client)
    create(client, person_id)

    def stored_hash():
        with session_factory() as session:
            return session.execute(text("SELECT password_hash FROM person WHERE id=:id"), {"id": person_id}).scalar()

    before = stored_hash()
    assert client.patch(f"{URL}/1", json={"hire_date": "2021-01-01"}).status_code == 200  # sin contraseña: no cambia
    assert stored_hash() == before
    response = client.patch(f"{URL}/1", json={"password": "nueva-clave-2"})
    assert response.status_code == 200 and "nueva-clave-2" not in response.text
    after = stored_hash()
    assert after != before and verify_password(after, "nueva-clave-2") and not verify_password(after, "clave-segura-1")


@pytest.mark.parametrize("payload", [{"password": None}, {"password": "corta"}, {"password": "x" * 129}, {"email": "x@y.com"}])
def test_update_rejects_invalid_password_or_email_change(client, payload):
    create(client, make_person(client))
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_creating_staff_does_not_duplicate_or_change_person(client, session_factory):
    person_id = make_person(client, first_name="Ana")
    create(client, person_id)
    assert client.get(f"{PERSONS}/{person_id}").json()["data"]["result"]["first_name"] == "Ana"
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM person")).scalar() == 1
        assert session.execute(text("SELECT COUNT(*) FROM staff_member")).scalar() == 1


def test_get_and_not_found(client):
    person_id = make_person(client)
    create(client, person_id)
    assert client.get(f"{URL}/1").json()["data"]["result"]["person"]["id"] == person_id
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.get(f"{URL}/0"), 422)


def test_update_staff_specific_fields(client):
    person_id = make_person(client)
    create(client, person_id, employee_number="EMP-1", hire_date="2020-01-01")
    only_hire_date = client.patch(f"{URL}/1", json={"hire_date": "2021-06-15"}).json()["data"]["result"]
    assert (only_hire_date["employee_number"], only_hire_date["hire_date"]) == ("EMP-1", "2021-06-15")
    cleared = client.patch(f"{URL}/1", json={"hire_date": None, "employee_number": None}).json()["data"]["result"]
    assert cleared["hire_date"] is None and cleared["employee_number"] is None
    assert cleared["person_id"] == person_id


def test_update_employee_number_conflict_and_own_value(client):
    a, b = make_person(client), make_person(client, "Luis", "Gómez")
    create(client, a, employee_number="EMP-1")
    create(client, b, employee_number="EMP-2")
    assert_error(client.patch(f"{URL}/2", json={"employee_number": "emp-1"}), 409)
    assert client.patch(f"{URL}/1", json={"employee_number": "EMP-1"}).status_code == 200


@pytest.mark.parametrize(
    "payload", [{}, {"person_id": 2}, {"id": 3}, {"is_active": False}, {"employee_number": "a b"}, {"first_name": "X"}]
)
def test_update_rejects_invalid_payload(client, payload):
    create(client, make_person(client))
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_update_not_found(client):
    assert_error(client.patch(f"{URL}/999", json={"hire_date": "2020-01-01"}), 404)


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


def test_deactivating_person_does_not_change_existing_staff(client):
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
    create(client, people[0], employee_number="EMP-1")
    create(client, people[1], employee_number="EMP-2")
    create(client, people[2])

    def names(**params):
        data = client.get(URL, params=params).json()["data"]["result"]
        return [p["person"]["first_name"] for p in data["items"]]

    assert names(name="ana") == ["Ana", "Ana María"]
    assert names(name="gómez") == ["Luis"]
    assert names(document_number=" 22 2") == ["Luis"]
    assert names(document_number="22") == []
    assert names(employee_number="emp-1") == ["Ana"]
    assert names(sort_by="last_name") == ["Luis", "Ana", "Ana María"]
    assert names(sort_by="last_name", order="desc", page_size=2) == ["Ana María", "Ana"]
    assert client.get(URL, params={"page": 2, "page_size": 2}).json()["data"]["result"]["total"] == 3


@pytest.mark.parametrize("params", [{"page": 0}, {"sort_by": "hire_date"}, {"order": "up"}, {"is_active": "x"}])
def test_list_rejects_invalid_query(client, params):
    assert_error(client.get(URL, params=params), 422)


def test_registering_staff_assigns_no_roles_or_specialties(client, session_factory):
    person_id = make_person(client)
    create(client, person_id)
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM staff_role")).scalar() == 0
        assert session.execute(text("SELECT COUNT(*) FROM staff_specialty")).scalar() == 0


def test_response_does_not_expose_employment_status_or_relations(client):
    result = create(client, make_person(client)).json()["data"]["result"]
    assert set(result) == {
        "id", "person_id", "employee_number", "hire_date", "is_active",
        "created_at", "updated_at", "person",
    }  # fmt: skip
