import pytest
from sqlalchemy import text

URL = "/api/v1/special-conditions"


def create(client, name="Alergia a la penicilina", **extra):
    return client.post(URL, json={"name": name, **extra})


def assert_error(response, code):
    body = response.json()
    assert response.status_code == code
    assert body["error"] is True and body["code"] == code
    assert body["data"]["result"] is None
    return body


def test_create_special_condition(client):
    response = create(client, "Diabetes", description="Control de glucosa")
    body = response.json()
    result = body["data"]["result"]
    assert response.status_code == 201 and body["code"] == 201 and body["error"] is False
    assert result["id"] == 1
    assert result["name"] == "Diabetes"
    assert result["description"] == "Control de glucosa"
    assert result["is_active"] is True
    assert result["created_at"] and result["updated_at"]


def test_create_normalizes_outer_spaces(client):
    assert create(client, "  Hipertensión  ").json()["data"]["result"]["name"] == "Hipertensión"


@pytest.mark.parametrize("name", ["", "   "])
def test_create_rejects_empty_name(client, name):
    body = assert_error(create(client, name), 422)
    assert body["data"]["details"]["errors"][0]["loc"] == ["body", "name"]


def test_create_rejects_name_too_long_and_unexpected_fields(client):
    assert_error(create(client, "x" * 121), 422)
    for field in ("id", "created_at", "updated_at", "is_active"):
        assert_error(client.post(URL, json={"name": "A", field: 1}), 422)


def test_duplicate_name_ignores_case_and_outer_spaces(client):
    create(client, "Diabetes")
    assert_error(create(client, "diabetes"), 409)
    assert_error(create(client, "  DIABETES "), 409)


def test_get_and_not_found(client):
    create(client)
    assert client.get(f"{URL}/1").json()["data"]["result"]["name"] == "Alergia a la penicilina"
    assert_error(client.get(f"{URL}/999"), 404)


@pytest.mark.parametrize("item_id", ["0", "-1", "abc"])
def test_get_invalid_id(client, item_id):
    assert_error(client.get(f"{URL}/{item_id}"), 422)


def test_partial_update_name_or_description(client):
    create(client, "Diabetes", description="original")
    only_description = client.patch(f"{URL}/1", json={"description": "nueva"}).json()["data"]["result"]
    assert (only_description["name"], only_description["description"]) == ("Diabetes", "nueva")
    only_name = client.patch(f"{URL}/1", json={"name": "Diabetes tipo 2"}).json()["data"]["result"]
    assert (only_name["name"], only_name["description"]) == ("Diabetes tipo 2", "nueva")
    cleared = client.patch(f"{URL}/1", json={"description": None}).json()["data"]["result"]
    assert cleared["description"] is None


def test_update_changes_updated_at_not_created_at(client, session_factory):
    create(client)
    with session_factory() as session:
        session.execute(
            text("UPDATE special_condition SET created_at='2020-01-01 00:00:00', updated_at='2020-01-01 00:00:00'")
        )
        session.commit()
    result = client.patch(f"{URL}/1", json={"description": "x"}).json()["data"]["result"]
    assert result["created_at"].startswith("2020-01-01")
    assert not result["updated_at"].startswith("2020-01-01")


def test_update_conflicts_and_own_name(client):
    create(client, "A")
    create(client, "B")
    assert_error(client.patch(f"{URL}/2", json={"name": "a"}), 409)
    assert client.patch(f"{URL}/1", json={"name": "A"}).status_code == 200
    assert_error(client.patch(f"{URL}/999", json={"name": "x"}), 404)


@pytest.mark.parametrize(
    "payload", [{}, {"name": None}, {"name": " "}, {"id": 2}, {"created_at": "2020-01-01T00:00:00Z"}]
)
def test_update_rejects_invalid_payload(client, payload):
    create(client)
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_deactivation_keeps_record_and_filters_work(client):
    create(client, "A")
    create(client, "B")
    off = client.patch(f"{URL}/1/status", json={"is_active": False}).json()
    assert off["data"]["result"]["is_active"] is False

    assert client.get(f"{URL}/1").json()["data"]["result"]["is_active"] is False
    inactive = client.get(URL, params={"is_active": False}).json()["data"]["result"]
    assert [i["name"] for i in inactive["items"]] == ["A"]
    active = client.get(URL, params={"is_active": True}).json()["data"]["result"]
    assert [i["name"] for i in active["items"]] == ["B"]
    assert client.get(URL).json()["data"]["result"]["total"] == 2


def test_status_validation(client):
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)
    create(client)
    for value in ("false", 1, None):
        assert_error(client.patch(f"{URL}/1/status", json={"is_active": value}), 422)


def test_list_search_pagination_and_sorting(client):
    for name in ("Diabetes", "Alergia al látex", "Alergia a la penicilina", "Embarazo"):
        create(client, name)

    search = client.get(URL, params={"name": "ALERGIA"}).json()["data"]["result"]
    assert search["total"] == 2

    by_name = client.get(URL, params={"sort_by": "name"}).json()["data"]["result"]["items"]
    assert [i["name"] for i in by_name] == [
        "Alergia a la penicilina", "Alergia al látex", "Diabetes", "Embarazo",
    ]  # fmt: skip
    desc = client.get(URL, params={"sort_by": "name", "order": "desc", "page_size": 2}).json()
    assert [i["name"] for i in desc["data"]["result"]["items"]] == ["Embarazo", "Diabetes"]
    assert desc["data"]["result"]["total"] == 4

    page2 = client.get(URL, params={"page": 2, "page_size": 3}).json()["data"]["result"]
    assert [i["name"] for i in page2["items"]] == ["Embarazo"]


@pytest.mark.parametrize(
    "params", [{"page": 0}, {"page_size": 101}, {"sort_by": "description"}, {"order": "up"}]
)
def test_list_rejects_invalid_query(client, params):
    assert_error(client.get(URL, params=params), 422)


def test_list_filter_escapes_like_wildcards(client):
    create(client)
    assert client.get(URL, params={"name": "%"}).json()["data"]["result"]["total"] == 0
