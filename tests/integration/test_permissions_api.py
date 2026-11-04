import pytest
from sqlalchemy import text

URL = "/api/v1/permissions"


def create(client, name="person.create", **extra):
    return client.post(URL, json={"name": name, **extra})


def assert_error(response, code):
    body = response.json()
    assert response.status_code == code
    assert body["error"] is True and body["code"] == code
    assert body["data"]["result"] is None
    return body


def test_create_permission(client):
    response = create(client, "person.create", description="Crear personas")
    body = response.json()
    assert response.status_code == 201
    assert body["code"] == 201 and body["error"] is False
    assert body["data"]["result"] == {
        "id": 1,
        "name": "person.create",
        "description": "Crear personas",
        "is_active": True,
    }


def test_create_trims_name(client):
    assert create(client, "  person.read ").json()["data"]["result"]["name"] == "person.read"


@pytest.mark.parametrize("name", ["", "   "])
def test_create_rejects_empty_name(client, name):
    body = assert_error(create(client, name), 422)
    assert body["data"]["details"]["errors"][0]["loc"] == ["body", "name"]


@pytest.mark.parametrize("name", ["Permission_create", "Person.create", "person..create", "person.create!"])
def test_create_rejects_invalid_format(client, name):
    assert_error(create(client, name), 422)


def test_create_rejects_unexpected_fields(client):
    assert_error(client.post(URL, json={"name": "a.b", "id": 3}), 422)
    assert_error(client.post(URL, json={"name": "a.b", "is_active": False}), 422)


def test_create_duplicate_is_conflict(client):
    create(client)
    assert_error(create(client), 409)
    assert_error(create(client, "  person.create "), 409)


def test_get_permission_and_not_found(client):
    create(client)
    assert client.get(f"{URL}/1").json()["data"]["result"]["name"] == "person.create"
    assert_error(client.get(f"{URL}/999"), 404)


@pytest.mark.parametrize("permission_id", ["0", "-1", "abc"])
def test_get_invalid_id(client, permission_id):
    assert_error(client.get(f"{URL}/{permission_id}"), 422)


def test_update_description_only(client):
    create(client, description="original")
    result = client.patch(f"{URL}/1", json={"description": "nueva"}).json()["data"]["result"]
    assert result["description"] == "nueva"
    assert result["name"] == "person.create"
    cleared = client.patch(f"{URL}/1", json={"description": None}).json()["data"]["result"]
    assert cleared["description"] is None


def test_name_is_immutable(client):
    create(client)
    assert_error(client.patch(f"{URL}/1", json={"name": "person.read"}), 422)
    assert_error(client.patch(f"{URL}/1", json={"name": "person.read", "description": "x"}), 422)
    assert client.get(f"{URL}/1").json()["data"]["result"]["name"] == "person.create"


@pytest.mark.parametrize("payload", [{}, {"id": 4}, {"is_active": False}])
def test_update_rejects_invalid_payload(client, payload):
    create(client)
    assert_error(client.patch(f"{URL}/1", json=payload), 422)


def test_update_not_found(client):
    assert_error(client.patch(f"{URL}/999", json={"description": "x"}), 404)


def test_deactivate_keeps_record_and_it_stays_queryable(client):
    create(client)
    off = client.patch(f"{URL}/1/status", json={"is_active": False}).json()
    assert off["data"]["result"]["is_active"] is False

    assert client.get(f"{URL}/1").json()["data"]["result"]["is_active"] is False
    inactive = client.get(URL, params={"is_active": False}).json()["data"]["result"]
    assert [p["name"] for p in inactive["items"]] == ["person.create"]
    assert client.get(URL, params={"is_active": True}).json()["data"]["result"]["total"] == 0

    on = client.patch(f"{URL}/1/status", json={"is_active": True}).json()
    assert on["data"]["result"]["is_active"] is True


def test_status_not_found_and_strict_boolean(client):
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)
    create(client)
    for value in ("false", 1, None):
        assert_error(client.patch(f"{URL}/1/status", json={"is_active": value}), 422)


def test_list_paginates_and_filters(client):
    for name in ("person.create", "person.read", "schedule.manage", "role.manage"):
        create(client, name)
    client.patch(f"{URL}/3/status", json={"is_active": False})

    page = client.get(URL, params={"page": 2, "page_size": 3}).json()["data"]["result"]
    assert page["total"] == 4 and (page["page"], page["page_size"]) == (2, 3)
    assert [p["name"] for p in page["items"]] == ["role.manage"]

    by_name = client.get(URL, params={"name": "person"}).json()["data"]["result"]
    assert [p["name"] for p in by_name["items"]] == ["person.create", "person.read"]

    inactive = client.get(URL, params={"is_active": False}).json()["data"]["result"]
    assert [p["name"] for p in inactive["items"]] == ["schedule.manage"]


def test_list_filter_escapes_like_wildcards(client):
    create(client)
    assert client.get(URL, params={"name": "%"}).json()["data"]["result"]["total"] == 0


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 101}, {"is_active": "maybe"}])
def test_list_rejects_invalid_query(client, params):
    assert_error(client.get(URL, params=params), 422)


def test_no_role_relations_are_created(client, session_factory):
    """Mientras `role_permission` no se implemente, ninguna operación crea relaciones."""
    client.post("/api/v1/roles", json={"name": "admin"})
    create(client)
    client.patch(f"{URL}/1", json={"description": "x"})
    client.patch(f"{URL}/1/status", json={"is_active": False})
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM role_permission")).scalar() == 0
