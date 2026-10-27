import pytest

URL = "/api/v1/clinics"
VALID = {"name": "Sede Central", "address": "Av. Principal 123"}


def create(client, **overrides):
    return client.post(URL, json={**VALID, **overrides})


def assert_error(response, code):
    body = response.json()
    assert response.status_code == code
    assert body["error"] is True and body["code"] == code
    assert body["data"]["result"] is None
    return body


def test_create_with_required_fields_only(client):
    response = create(client)
    result = response.json()["data"]["result"]
    assert response.status_code == 201 and response.json()["code"] == 201
    assert result["id"] == 1
    assert (result["name"], result["address"]) == ("Sede Central", "Av. Principal 123")
    assert result["phone"] is None and result["email"] is None and result["description"] is None
    assert result["is_active"] is True
    assert result["created_at"] and result["updated_at"]
    assert "time_zone" not in result


def test_create_with_all_fields_and_normalization(client):
    result = create(
        client,
        name="  Sede Norte ",
        address="  Jr. Lima 45 ",
        phone="+51 987 654 321",
        email="contacto@example.com",
        description="Sede secundaria",
    ).json()["data"]["result"]
    assert result["name"] == "Sede Norte" and result["address"] == "Jr. Lima 45"
    assert result["phone"] == "+51 987 654 321"
    assert result["email"] == "contacto@example.com"


@pytest.mark.parametrize("field", ["name", "address"])
@pytest.mark.parametrize("value", ["", "   "])
def test_create_rejects_empty_name_or_address(client, field, value):
    body = assert_error(create(client, **{field: value}), 422)
    assert body["data"]["details"]["errors"][0]["loc"] == ["body", field]


def test_create_requires_address(client):
    assert_error(client.post(URL, json={"name": "Sin dirección"}), 422)


@pytest.mark.parametrize("email", ["no-es-correo", "a@", "@b.com", "a b@c.com", ""])
def test_create_rejects_invalid_email(client, email):
    assert_error(create(client, email=email), 422)


@pytest.mark.parametrize(
    "phone", ["abc", "12345", "+", "1234567890123456", "12-34-ab-56", "++51987654321", ""]
)
def test_create_rejects_invalid_phone(client, phone):
    assert_error(create(client, phone=phone), 422)


@pytest.mark.parametrize("phone", ["987654321", "+51 987 654 321", "(01) 234-5678", "+1.415.555.0100"])
def test_create_accepts_various_phone_formats(client, phone):
    assert create(client, name=f"S {phone}", phone=phone).status_code == 201


def test_create_rejects_unexpected_fields(client):
    for field in ("id", "created_at", "updated_at", "is_active", "time_zone"):
        assert_error(create(client, **{field: "x"}), 422)


def test_duplicate_name_ignores_case_and_spaces(client):
    create(client)
    assert_error(create(client, name="sede central"), 409)
    assert_error(create(client, name="  SEDE CENTRAL "), 409)


def test_get_and_not_found(client):
    create(client)
    assert client.get(f"{URL}/1").json()["data"]["result"]["name"] == "Sede Central"
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.get(f"{URL}/0"), 422)


def test_partial_update(client):
    create(client, phone="987654321", email="a@example.com")
    result = client.patch(f"{URL}/1", json={"address": "Nueva dirección 9"}).json()["data"]["result"]
    assert result["address"] == "Nueva dirección 9"
    assert (result["name"], result["phone"], result["email"]) == ("Sede Central", "987654321", "a@example.com")

    cleared = client.patch(f"{URL}/1", json={"phone": None, "email": None}).json()["data"]["result"]
    assert cleared["phone"] is None and cleared["email"] is None


@pytest.mark.parametrize(
    "payload",
    [{}, {"name": None}, {"address": None}, {"name": " "}, {"address": ""}, {"email": "mal"},
     {"phone": "abc"}, {"id": 3}, {"is_active": False}],
)  # fmt: skip
def test_update_rejects_invalid_payload(client, payload):
    create(client)
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_update_conflict_and_not_found(client):
    create(client)
    create(client, name="Otra")
    assert_error(client.patch(f"{URL}/2", json={"name": "SEDE central"}), 409)
    assert client.patch(f"{URL}/1", json={"name": "SEDE CENTRAL"}).status_code == 200
    assert_error(client.patch(f"{URL}/999", json={"name": "x"}), 404)


def test_deactivation_keeps_record_and_filters(client):
    create(client, name="A")
    create(client, name="B")
    off = client.patch(f"{URL}/1/status", json={"is_active": False}).json()
    assert off["data"]["result"]["is_active"] is False
    assert client.get(f"{URL}/1").json()["data"]["result"]["is_active"] is False
    inactive = client.get(URL, params={"is_active": False}).json()["data"]["result"]
    assert [c["name"] for c in inactive["items"]] == ["A"]
    assert client.get(URL).json()["data"]["result"]["total"] == 2


def test_status_validation(client):
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)
    create(client)
    for value in ("false", 1, None):
        assert_error(client.patch(f"{URL}/1/status", json={"is_active": value}), 422)


def test_list_search_sort_and_pagination(client):
    for name in ("Sede Norte", "Sede Sur", "Central", "Sede Este"):
        create(client, name=name)
    assert client.get(URL, params={"name": "SEDE"}).json()["data"]["result"]["total"] == 3
    by_name = client.get(URL, params={"sort_by": "name"}).json()["data"]["result"]["items"]
    assert [c["name"] for c in by_name] == ["Central", "Sede Este", "Sede Norte", "Sede Sur"]
    page = client.get(URL, params={"sort_by": "name", "order": "desc", "page": 2, "page_size": 3})
    assert [c["name"] for c in page.json()["data"]["result"]["items"]] == ["Central"]
    assert_error(client.get(URL, params={"sort_by": "address"}), 422)
