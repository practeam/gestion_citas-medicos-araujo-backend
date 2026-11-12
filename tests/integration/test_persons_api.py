from datetime import date, timedelta

import pytest
from sqlalchemy import text

URL = "/api/v1/persons"
VALID = {"first_name": "Ana", "last_name": "Pérez"}


def create(client, **overrides):
    return client.post(URL, json={**VALID, **overrides})


def assert_error(response, code):
    body = response.json()
    assert response.status_code == code
    assert body["error"] is True and body["code"] == code
    assert body["data"]["result"] is None
    return body


def test_register_with_required_fields_only(client):
    response = create(client)
    result = response.json()["data"]["result"]
    assert response.status_code == 201 and response.json()["code"] == 201
    assert (result["first_name"], result["last_name"]) == ("Ana", "Pérez")
    for field in ("document_type", "document_number", "birth_date", "phone", "phone_whatsapp", "email", "address"):
        assert result[field] is None
    assert result["is_active"] is True
    assert result["created_at"] and result["updated_at"]


def test_two_numbers_phone_and_phone_whatsapp(client):
    result = create(client, phone="987654321", phone_whatsapp=" +51 912 345 678 ").json()["data"]["result"]
    assert (result["phone"], result["phone_whatsapp"]) == ("987654321", "+51 912 345 678")
    changed = client.patch(f"{URL}/1", json={"phone_whatsapp": "+51 999 888 777"}).json()["data"]["result"]
    assert (changed["phone"], changed["phone_whatsapp"]) == ("987654321", "+51 999 888 777")
    cleared = client.patch(f"{URL}/1", json={"phone_whatsapp": None}).json()["data"]["result"]
    assert cleared["phone_whatsapp"] is None and cleared["phone"] == "987654321"


@pytest.mark.parametrize("value", ["abc", "123", "++51987654321", "1234567890123456"])
def test_rejects_invalid_phone_whatsapp(client, value):
    assert_error(create(client, phone_whatsapp=value), 422)


def test_response_never_exposes_password_hash(client):
    create(client)
    assert "password_hash" not in client.get(f"{URL}/1").json()["data"]["result"]


def test_register_with_all_fields_and_normalization(client):
    result = create(
        client,
        first_name="  María José ",
        last_name=" García ",
        maternal_last_name=" López ",
        document_type=" dni ",
        document_number=" 12 345 678a ",
        birth_date="1990-05-17",
        phone="+51 987 654 321",
        email="ana@example.com",
        address=" Calle Falsa 123 ",
    ).json()["data"]["result"]
    assert result["first_name"] == "María José" and result["last_name"] == "García"
    assert result["maternal_last_name"] == "López"
    assert (result["document_type"], result["document_number"]) == ("DNI", "12345678A")
    assert result["birth_date"] == "1990-05-17"
    assert result["address"] == "Calle Falsa 123"


@pytest.mark.parametrize("field", ["first_name", "last_name"])
@pytest.mark.parametrize("value", ["", "   "])
def test_rejects_empty_names(client, field, value):
    body = assert_error(create(client, **{field: value}), 422)
    assert body["data"]["details"]["errors"][0]["loc"] == ["body", field]


def test_rejects_name_too_long(client):
    assert_error(create(client, first_name="x" * 101), 422)


@pytest.mark.parametrize("birth_date", ["2999-01-01", "not-a-date", "1990-13-40"])
def test_rejects_invalid_or_future_birth_date(client, birth_date):
    assert_error(create(client, birth_date=birth_date), 422)


def test_birth_date_today_is_allowed_but_tomorrow_is_not(client):
    assert create(client, birth_date=date.today().isoformat()).status_code == 201
    assert_error(create(client, birth_date=(date.today() + timedelta(days=1)).isoformat()), 422)


@pytest.mark.parametrize("email", ["mal", "a@", "a b@c.com"])
def test_rejects_invalid_email(client, email):
    assert_error(create(client, email=email), 422)


def test_rejects_invalid_phone(client):
    assert_error(create(client, phone="abc"), 422)
    assert_error(create(client, phone="123"), 422)


def test_document_type_and_number_go_together(client):
    assert_error(create(client, document_type="DNI"), 422)
    assert_error(create(client, document_number="123"), 422)
    assert_error(create(client, document_type="DNI", document_number=None), 422)


@pytest.mark.parametrize(
    ("doc_type", "number"), [("D N I", "123"), ("DNI!", "123"), ("DNI", "12#3"), ("DNI", "  ")]
)
def test_rejects_malformed_document(client, doc_type, number):
    assert_error(create(client, document_type=doc_type, document_number=number), 422)


def test_foreign_documents_are_accepted(client):
    assert create(client, document_type="PASSPORT", document_number="X1234567").status_code == 201
    assert create(client, document_type="CE", document_number="001-2345/6").status_code == 201


def test_document_uniqueness_is_per_type_and_normalized(client):
    create(client, document_type="DNI", document_number="12345678")
    assert_error(create(client, document_type="dni", document_number=" 1234 5678 "), 409)
    assert create(client, document_type="CE", document_number="12345678").status_code == 201


def test_people_without_document_never_conflict(client):
    assert create(client).status_code == 201
    assert create(client).status_code == 201


def test_phone_and_email_are_not_unique_identifiers(client):
    assert create(client, phone="987654321", email="a@example.com").status_code == 201
    assert create(client, phone="987654321", email="a@example.com").status_code == 201


def test_rejects_unexpected_fields(client):
    for field in ("id", "created_at", "updated_at", "is_active", "password_hash"):
        assert_error(create(client, **{field: "x"}), 422)


def test_registering_person_creates_no_patient_or_staff(client, session_factory):
    create(client)
    with session_factory() as session:
        for table in ("patient", "staff_member", "staff_role", "patient_special_condition"):
            assert session.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() == 0


def test_get_and_not_found(client):
    create(client)
    assert client.get(f"{URL}/1").json()["data"]["result"]["first_name"] == "Ana"
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.get(f"{URL}/0"), 422)


def test_partial_update(client):
    create(client, document_type="DNI", document_number="111", phone="987654321")
    result = client.patch(f"{URL}/1", json={"first_name": " Lucía "}).json()["data"]["result"]
    assert (result["first_name"], result["last_name"], result["document_number"]) == ("Lucía", "Pérez", "111")
    assert result["phone"] == "987654321"
    cleared = client.patch(f"{URL}/1", json={"phone": None, "address": None}).json()["data"]["result"]
    assert cleared["phone"] is None


def test_update_changes_updated_at_only(client, session_factory):
    create(client)
    with session_factory() as session:
        session.execute(text("UPDATE person SET created_at='2020-01-01 00:00:00', updated_at='2020-01-01 00:00:00'"))
        session.commit()
    result = client.patch(f"{URL}/1", json={"address": "Nueva 1"}).json()["data"]["result"]
    assert result["created_at"].startswith("2020-01-01")
    assert not result["updated_at"].startswith("2020-01-01")


@pytest.mark.parametrize(
    "payload",
    [{}, {"first_name": None}, {"last_name": ""}, {"email": "mal"}, {"birth_date": "2999-01-01"},
     {"id": 2}, {"is_active": False}, {"password_hash": "x"}],
)  # fmt: skip
def test_update_rejects_invalid_payload(client, payload):
    create(client)
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_update_document_coherence_and_uniqueness(client):
    create(client)  # id 1 sin documento
    create(client, document_type="DNI", document_number="111")  # id 2
    # Solo uno de los dos campos sobre una persona sin documento → incompleto.
    assert_error(client.patch(f"{URL}/1", json={"document_type": "DNI"}), 422)
    # Quitar solo uno de los dos campos de una persona con documento → incompleto.
    assert_error(client.patch(f"{URL}/2", json={"document_number": None}), 422)
    # Documento duplicado.
    assert_error(client.patch(f"{URL}/1", json={"document_type": "dni", "document_number": "111"}), 409)
    # Asignar uno propio y quitar ambos es válido.
    ok = client.patch(f"{URL}/1", json={"document_type": "CE", "document_number": "9"}).json()
    assert ok["data"]["result"]["document_type"] == "CE"
    gone = client.patch(f"{URL}/2", json={"document_type": None, "document_number": None}).json()
    assert gone["data"]["result"]["document_type"] is None


def test_update_keeping_own_document_is_allowed(client):
    create(client, document_type="DNI", document_number="111")
    r = client.patch(f"{URL}/1", json={"document_type": "dni", "document_number": "111", "first_name": "X"})
    assert r.status_code == 200


def test_update_not_found(client):
    assert_error(client.patch(f"{URL}/999", json={"first_name": "x"}), 404)


def test_deactivation_keeps_record_and_does_not_touch_relations(client, session_factory):
    create(client)
    off = client.patch(f"{URL}/1/status", json={"is_active": False}).json()
    assert off["data"]["result"]["is_active"] is False
    assert client.get(f"{URL}/1").json()["data"]["result"]["is_active"] is False
    assert client.get(URL, params={"is_active": False}).json()["data"]["result"]["total"] == 1
    assert client.get(URL, params={"is_active": True}).json()["data"]["result"]["total"] == 0
    on = client.patch(f"{URL}/1/status", json={"is_active": True}).json()
    assert on["data"]["result"]["is_active"] is True


def test_status_validation(client):
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)
    create(client)
    for value in ("false", 1, None):
        assert_error(client.patch(f"{URL}/1/status", json={"is_active": value}), 422)


def test_list_search_filters_pagination_and_sorting(client):
    create(client, first_name="Ana", last_name="Pérez", maternal_last_name="Soto", document_type="DNI", document_number="111")
    create(client, first_name="Luis", last_name="Gómez", document_type="CE", document_number="222")
    create(client, first_name="Ana María", last_name="Rojas")
    create(client, first_name="Pedro", last_name="Pérez Díaz")

    def names(**params):
        data = client.get(URL, params=params).json()["data"]["result"]
        return [p["first_name"] for p in data["items"]]

    assert names(name="ana") == ["Ana", "Ana María"]
    assert names(name="ana pérez") == ["Ana"]  # cada palabra debe coincidir
    assert names(name="soto") == ["Ana"]  # apellido materno
    assert names(name="pérez") == ["Ana", "Pedro"]
    assert names(document_type="ce") == ["Luis"]
    assert names(document_number=" 11 1 ") == ["Ana"]
    assert names(document_number="11") == []  # coincidencia exacta, no parcial
    assert names(sort_by="first_name", order="desc", page_size=2) == ["Pedro", "Luis"]
    assert names(sort_by="last_name") == ["Luis", "Ana", "Pedro", "Ana María"]
    page = client.get(URL, params={"page": 2, "page_size": 3}).json()["data"]["result"]
    assert page["total"] == 4 and len(page["items"]) == 1


@pytest.mark.parametrize("params", [{"page": 0}, {"sort_by": "email"}, {"order": "up"}, {"is_active": "x"}])
def test_list_rejects_invalid_query(client, params):
    assert_error(client.get(URL, params=params), 422)


def test_search_escapes_like_wildcards(client):
    create(client)
    assert client.get(URL, params={"name": "%"}).json()["data"]["result"]["total"] == 0
