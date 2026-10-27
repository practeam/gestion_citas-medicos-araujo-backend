import pytest
from fastapi.testclient import TestClient

URL = "/api/v1/roles"


def create(client: TestClient, name: str = "admin", **extra):
    return client.post(URL, json={"name": name, **extra})


def assert_error(response, code: int):
    body = response.json()
    assert response.status_code == code
    assert body["error"] is True
    assert body["code"] == code
    assert body["data"]["result"] is None
    return body


def test_create_role_returns_201_with_envelope(client):
    response = create(client, "admin", description="Administrador")
    body = response.json()
    assert response.status_code == 201
    assert body["error"] is False
    assert body["code"] == 201
    assert body["data"]["result"] == {
        "id": 1,
        "name": "admin",
        "description": "Administrador",
        "is_active": True,
    }


def test_create_role_trims_name(client):
    assert create(client, "  dentist  ").json()["data"]["result"]["name"] == "dentist"


def test_create_role_without_description(client):
    assert create(client).json()["data"]["result"]["description"] is None


@pytest.mark.parametrize("name", ["", "   "])
def test_create_role_rejects_empty_name(client, name):
    body = assert_error(create(client, name), 422)
    assert body["data"]["details"]["errors"][0]["loc"] == ["body", "name"]


def test_create_role_rejects_missing_name(client):
    assert_error(client.post(URL, json={}), 422)


def test_create_role_rejects_name_too_long(client):
    assert_error(create(client, "x" * 81), 422)


@pytest.mark.parametrize("field", ["id", "is_active"])
def test_create_role_rejects_unexpected_fields(client, field):
    assert_error(client.post(URL, json={"name": "admin", field: 5}), 422)


def test_create_role_duplicate_name_is_conflict(client):
    create(client, "admin")
    assert_error(create(client, "admin"), 409)


def test_duplicate_name_ignores_case_and_outer_spaces(client):
    create(client, "admin")
    assert_error(create(client, "  ADMIN "), 409)


def test_get_role(client):
    create(client, "admin")
    body = client.get(f"{URL}/1").json()
    assert body["code"] == 200
    assert body["data"]["result"]["name"] == "admin"


def test_get_role_not_found(client):
    assert_error(client.get(f"{URL}/999"), 404)


@pytest.mark.parametrize("role_id", ["0", "-1", "abc"])
def test_get_role_invalid_id(client, role_id):
    assert_error(client.get(f"{URL}/{role_id}"), 422)


def test_partial_update_keeps_untouched_fields(client):
    create(client, "admin", description="original")
    body = client.patch(f"{URL}/1", json={"description": "nueva"}).json()
    assert body["data"]["result"]["name"] == "admin"
    assert body["data"]["result"]["description"] == "nueva"


def test_update_name_and_clear_description(client):
    create(client, "admin", description="original")
    result = client.patch(f"{URL}/1", json={"name": "owner", "description": None}).json()["data"][
        "result"
    ]
    assert result["name"] == "owner"
    assert result["description"] is None


def test_update_with_own_name_is_allowed(client):
    create(client, "admin")
    assert client.patch(f"{URL}/1", json={"name": "ADMIN"}).status_code == 200


def test_update_to_existing_name_is_conflict(client):
    create(client, "admin")
    create(client, "dentist")
    assert_error(client.patch(f"{URL}/2", json={"name": "Admin"}), 409)


def test_update_not_found(client):
    assert_error(client.patch(f"{URL}/999", json={"name": "x"}), 404)


@pytest.mark.parametrize(
    "payload", [{}, {"name": None}, {"name": "  "}, {"id": 7}, {"is_active": False}]
)
def test_update_rejects_invalid_payload(client, payload):
    create(client)
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_deactivate_and_reactivate_role(client):
    create(client)
    off = client.patch(f"{URL}/1/status", json={"is_active": False}).json()
    assert off["data"]["result"]["is_active"] is False
    on = client.patch(f"{URL}/1/status", json={"is_active": True}).json()
    assert on["data"]["result"]["is_active"] is True


def test_status_not_found(client):
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)


@pytest.mark.parametrize("value", ["false", "no", 1, None])
def test_status_requires_boolean(client, value):
    create(client)
    assert_error(client.patch(f"{URL}/1/status", json={"is_active": value}), 422)


def test_list_roles_paginates_and_filters(client):
    for name in ("admin", "receptionist", "dentist", "assistant"):
        create(client, name)
    client.patch(f"{URL}/2/status", json={"is_active": False})

    result = client.get(URL, params={"page": 2, "page_size": 3}).json()["data"]["result"]
    assert result["total"] == 4
    assert (result["page"], result["page_size"]) == (2, 3)
    assert [r["name"] for r in result["items"]] == ["assistant"]

    inactive = client.get(URL, params={"is_active": False}).json()["data"]["result"]
    assert [r["name"] for r in inactive["items"]] == ["receptionist"]

    by_name = client.get(URL, params={"name": "ADM"}).json()["data"]["result"]
    assert [r["name"] for r in by_name["items"]] == ["admin"]


def test_list_filter_escapes_like_wildcards(client):
    create(client, "admin")
    assert client.get(URL, params={"name": "%"}).json()["data"]["result"]["total"] == 0


def test_list_empty_returns_empty_collection(client):
    result = client.get(URL).json()["data"]["result"]
    assert result == {"items": [], "total": 0, "page": 1, "page_size": 20}


@pytest.mark.parametrize(
    "params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"is_active": "maybe"}]
)
def test_list_rejects_invalid_query(client, params):
    assert_error(client.get(URL, params=params), 422)


def test_response_never_exposes_unknown_fields(client):
    create(client)
    assert set(client.get(f"{URL}/1").json()["data"]["result"]) == {
        "id",
        "name",
        "description",
        "is_active",
    }
