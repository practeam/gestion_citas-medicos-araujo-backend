import pytest
from sqlalchemy import text

from app.modules.conversations.services.conversation_service import ConversationService
from tests.integration.helpers import assert_error, make_person, make_staff, ok

URL = "/api/v1/conversations"


def create(client, person_id, channel="whatsapp", **extra):
    return client.post(URL, json={"person_id": person_id, "channel": channel, **extra})


def test_create_conversation_for_an_existing_person(client):
    person_id = make_person(client)
    result = ok(create(client, person_id), 201)
    assert (result["person_id"], result["channel"], result["status"]) == (person_id, "whatsapp", "open")
    assert result["closed_at"] is None
    assert result["started_at"] and result["created_at"] and result["updated_at"]


def test_a_person_who_is_not_a_patient_can_have_conversations(client, session_factory):
    person_id = make_person(client)
    ok(create(client, person_id), 201)
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM patient")).scalar() == 0


def test_missing_person_and_invalid_values(client):
    assert_error(create(client, 999), 422)
    person_id = make_person(client)
    for payload in ({"person_id": person_id, "channel": "sms"}, {"person_id": person_id, "channel": None},
                    {"person_id": person_id}, {"channel": "whatsapp"}, {"person_id": 0, "channel": "whatsapp"},
                    {"person_id": "x", "channel": "whatsapp"}):
        assert_error(client.post(URL, json=payload), 422)


@pytest.mark.parametrize("field", ["id", "status", "started_at", "closed_at", "created_at", "updated_at"])
def test_clients_cannot_set_server_managed_fields(client, field):
    assert_error(create(client, make_person(client), **{field: "2020-01-01T00:00:00Z"}), 422)


def test_a_person_may_have_several_conversations_per_channel(client):
    person_id = make_person(client)
    first, second = ok(create(client, person_id), 201), ok(create(client, person_id), 201)
    assert first["id"] != second["id"]


def test_get_and_not_found(client):
    conversation_id = ok(create(client, make_person(client)), 201)["id"]
    assert ok(client.get(f"{URL}/{conversation_id}"))["id"] == conversation_id
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.get(f"{URL}/0"), 422)


def test_closing_sets_closed_at_and_reopening_clears_it_explicitly(client):
    conversation_id = ok(create(client, make_person(client)), 201)["id"]
    url = f"{URL}/{conversation_id}/status"
    closed = ok(client.patch(url, json={"status": "closed"}))
    assert closed["status"] == "closed" and closed["closed_at"] is not None
    reopened = ok(client.patch(url, json={"status": "open"}))
    assert reopened["status"] == "open" and reopened["closed_at"] is None


def test_repeating_the_same_status_changes_nothing(client):
    conversation_id = ok(create(client, make_person(client)), 201)["id"]
    url = f"{URL}/{conversation_id}/status"
    first = ok(client.patch(url, json={"status": "closed"}))
    again = ok(client.patch(url, json={"status": "closed"}))
    assert again["closed_at"] == first["closed_at"]  # no se reescribe closed_at
    assert ok(client.patch(url, json={"status": "open"}))["closed_at"] is None
    assert ok(client.patch(url, json={"status": "open"}))["closed_at"] is None


@pytest.mark.parametrize("status", ["archived", "", None, 1, "OPEN"])
def test_invalid_status(client, status):
    conversation_id = ok(create(client, make_person(client)), 201)["id"]
    assert_error(client.patch(f"{URL}/{conversation_id}/status", json={"status": status}), 422)
    assert_error(client.patch(f"{URL}/999/status", json={"status": "closed"}), 404)


def test_closed_at_is_always_coherent_with_the_status(client, session_factory):
    ids = [ok(create(client, make_person(client)), 201)["id"] for _ in range(3)]
    client.patch(f"{URL}/{ids[0]}/status", json={"status": "closed"})
    client.patch(f"{URL}/{ids[1]}/status", json={"status": "closed"})
    client.patch(f"{URL}/{ids[1]}/status", json={"status": "open"})
    with session_factory() as session:
        rows = session.execute(text("SELECT status, closed_at FROM conversation ORDER BY id")).all()
    assert [(status, closed_at is not None) for status, closed_at in rows] == [("closed", True), ("open", False), ("open", False)]


def test_closing_keeps_the_conversation_queryable(client):
    conversation_id = ok(create(client, make_person(client)), 201)["id"]
    client.patch(f"{URL}/{conversation_id}/status", json={"status": "closed"})
    assert ok(client.get(f"{URL}/{conversation_id}"))["status"] == "closed"
    assert ok(client.get(URL, params={"status": "closed"}))["total"] == 1


def test_list_filters_sublist_and_sorting(client):
    p1, p2 = make_person(client), make_person(client)
    a = ok(create(client, p1), 201)["id"]
    ok(create(client, p1), 201)
    ok(create(client, p2), 201)
    client.patch(f"{URL}/{a}/status", json={"status": "closed"})

    def total(url=URL, **params):
        return ok(client.get(url, params=params))["total"]

    assert total() == 3
    assert total(person_id=p1) == 2 and total(channel="whatsapp") == 3
    assert total(status="closed") == 1 and total(status="open") == 2
    assert total(f"/api/v1/persons/{p1}/conversations") == 2
    assert total(f"/api/v1/persons/{p1}/conversations", status="closed") == 1
    assert total(started_from="2000-01-01T00:00:00Z") == 3 and total(started_from="2999-01-01T00:00:00Z") == 0
    assert [c["id"] for c in ok(client.get(URL, params={"sort_by": "id", "order": "asc"}))["items"]] == [a, a + 1, a + 2]
    assert len(ok(client.get(URL, params={"page": 2, "page_size": 2}))["items"]) == 1
    assert_error(client.get("/api/v1/persons/999/conversations"), 404)
    for params in ({"channel": "sms"}, {"status": "x"}, {"sort_by": "channel"}, {"started_from": "2026-01-01T00:00:00"}, {"page": 0}):
        assert_error(client.get(URL, params=params), 422)


def test_get_or_open_reuses_the_open_session_so_repeated_events_do_not_duplicate(client, session_factory):
    person_id = make_person(client)
    with session_factory() as session:
        service = ConversationService(session)
        first, created_first = service.get_or_open(person_id, "whatsapp")
        again, created_again = service.get_or_open(person_id, "whatsapp")
        assert (created_first, created_again) == (True, False) and again.id == first.id
        service.set_status(first.id, "closed")
        reopened, created = service.get_or_open(person_id, "whatsapp")  # la sesión cerrada ya no se reutiliza
        assert created is True and reopened.id != first.id
    assert ok(client.get(URL))["total"] == 2


def test_get_or_open_requires_an_existing_person(client, session_factory):
    from app.modules.conversations.conversation_exceptions import ConversationPersonNotFoundError

    with session_factory() as session, pytest.raises(ConversationPersonNotFoundError):
        ConversationService(session).get_or_open(999, "whatsapp")


def test_there_is_no_delete_endpoint(client):
    conversation_id = ok(create(client, make_person(client)), 201)["id"]
    assert client.delete(f"{URL}/{conversation_id}").status_code == 405
    assert make_staff(client)  # sanity: el módulo de personal sigue funcionando junto a conversaciones
