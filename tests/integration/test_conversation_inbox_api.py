"""Bandeja de atención e historial de mensajes: ventana de 24 h y retroceso por cursor."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.main import app
from app.modules.auth.auth_dependencies import get_current_user
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.models.message_model import Message
from app.modules.conversations.services.message_service import MessageService
from tests.integration.helpers import (
    all_permissions_user,
    assert_error,
    make_conversation,
    make_person,
    make_staff,
    ok,
)

INBOX = "/api/v1/conversations/inbox"
CONVERSATIONS = "/api/v1/conversations"


def now() -> datetime:
    return datetime.now(timezone.utc)


def active_conversation(client, session_factory, hours_ago: float, **person) -> int:
    conversation_id = make_conversation(client, make_person(client, **person))
    with session_factory() as session:
        session.get(Conversation, conversation_id).last_message_at = now() - timedelta(hours=hours_ago)
        session.commit()
    return conversation_id


def add_message(session_factory, conversation_id, hours_ago: float, content="m", inbound=False, at=None) -> int:
    with session_factory() as session:
        message = Message(
            conversation_id=conversation_id,
            direction="inbound" if inbound else "outbound",
            sender_type="person" if inbound else "staff",
            content=content,
            message_type="text",
            delivery_status="received" if inbound else "sent",
            created_at=at or now() - timedelta(hours=hours_ago),
        )
        session.add(message)
        session.commit()
        return message.id


def inbox(client, **params) -> dict:
    return ok(client.get(INBOX, params=params))


def inbox_ids(client, **params) -> list[int]:
    return [item["id"] for item in inbox(client, **params)["items"]]


def walk(client, url: str, limit: int, **params) -> tuple[list[dict], list[dict]]:
    """Recorre todas las páginas con el cursor; devuelve (elementos, páginas)."""
    items, pages, cursor = [], [], None
    while True:
        request = {"limit": limit, **params, **({"cursor": cursor} if cursor else {})}
        page = ok(client.get(url, params=request))
        pages.append(page)
        items.extend(page["items"])
        cursor = page["next_cursor"]
        if not page["has_more"]:
            assert cursor is None
            return items, pages
        assert cursor and len(pages) < 50


# --- bandeja ------------------------------------------------------------------------------------------------------


def test_inbox_shows_the_last_24_hours_most_recent_first(client, session_factory):
    a = active_conversation(client, session_factory, 20)
    b = active_conversation(client, session_factory, 1)
    c = active_conversation(client, session_factory, 5)
    active_conversation(client, session_factory, 30)  # fuera de la ventana
    page = inbox(client)
    assert [item["id"] for item in page["items"]] == [b, c, a]
    assert page["has_more"] is True and page["next_cursor"]  # hay historial anterior a las 24 h


def test_an_empty_inbox_has_nothing_more(client):
    assert inbox(client) == {"items": [], "next_cursor": None, "has_more": False}


def test_a_new_conversation_appears_in_the_inbox_immediately(client):
    conversation_id = make_conversation(client)
    assert inbox_ids(client) == [conversation_id]


def test_when_the_window_is_empty_the_cursor_leads_to_older_history(client, session_factory):
    old = [active_conversation(client, session_factory, hours) for hours in (30, 50, 100)]
    first = inbox(client)
    assert first["items"] == [] and first["has_more"] is True
    page = ok(client.get(INBOX, params={"cursor": first["next_cursor"]}))
    assert [item["id"] for item in page["items"]] == old and page["has_more"] is False


@pytest.mark.parametrize("limit", [1, 2, 3, 100])
def test_walking_back_covers_every_conversation_once_in_order(client, session_factory, limit):
    expected = [
        active_conversation(client, session_factory, hours) for hours in (0.5, 2, 10, 23, 25, 40, 80, 200)
    ]
    items, pages = walk(client, INBOX, limit)
    assert [item["id"] for item in items] == expected
    assert len({item["id"] for item in items}) == len(items)
    assert all(len(page["items"]) <= limit for page in pages)
    assert pages[-1]["has_more"] is False


def test_conversations_with_the_same_activity_instant_are_not_lost_between_pages(client, session_factory):
    same = now() - timedelta(hours=1)
    ids = [make_conversation(client, make_person(client)) for _ in range(5)]
    with session_factory() as session:
        for conversation_id in ids:
            session.get(Conversation, conversation_id).last_message_at = same
        session.commit()
    items, _ = walk(client, INBOX, 2)
    assert [item["id"] for item in items] == sorted(ids, reverse=True)


def test_new_activity_moves_a_conversation_to_the_top(client, session_factory):
    older = active_conversation(client, session_factory, 10)
    newer = active_conversation(client, session_factory, 1)
    assert inbox_ids(client) == [newer, older]
    with session_factory() as session:
        MessageService(session).record_inbound(older, "Hola de nuevo", "wamid.1")
    assert inbox_ids(client) == [older, newer]


def test_inbox_filters(client, session_factory):
    open_id = active_conversation(client, session_factory, 1)
    closed_id = active_conversation(client, session_factory, 2)
    ok(client.patch(f"{CONVERSATIONS}/{closed_id}/status", json={"status": "closed"}))
    assert inbox_ids(client, status="open") == [open_id]
    assert inbox_ids(client, status="closed") == [closed_id]
    assert inbox_ids(client, channel="whatsapp") == [open_id, closed_id]
    for params in ({"status": "x"}, {"channel": "sms"}, {"assignment": "otros"}):
        assert_error(client.get(INBOX, params=params), 422)


def test_inbox_filters_by_assignment(client, session_factory):
    mine, theirs, free = (active_conversation(client, session_factory, hours) for hours in (1, 2, 3))
    me, other = make_staff(client), make_staff(client)
    ok(client.post(f"{CONVERSATIONS}/{mine}/assignments", json={"staff_member_id": me}), 201)
    ok(client.post(f"{CONVERSATIONS}/{theirs}/assignments", json={"staff_member_id": other}), 201)

    app.dependency_overrides[get_current_user] = lambda: replace(all_permissions_user(), staff_member_id=me)
    assert inbox_ids(client, assignment="mine") == [mine]
    assert inbox_ids(client, assignment="unassigned") == [free]
    assert inbox_ids(client, assignment="all") == [mine, theirs, free]
    items = {item["id"]: item for item in inbox(client)["items"]}
    assert (items[mine]["assigned_staff_member_id"], items[theirs]["assigned_staff_member_id"]) == (me, other)
    assert items[free]["assigned_staff_member_id"] is None


def test_an_ended_assignment_makes_the_conversation_unassigned_again(client, session_factory):
    conversation_id = active_conversation(client, session_factory, 1)
    staff = make_staff(client)
    assignment = ok(client.post(f"{CONVERSATIONS}/{conversation_id}/assignments", json={"staff_member_id": staff}), 201)
    ok(client.patch(f"/api/v1/conversation-assignments/{assignment['id']}/end"))
    assert inbox_ids(client, assignment="unassigned") == [conversation_id]


def test_inbox_items_describe_the_contact_the_last_message_and_the_reply_window(client, session_factory):
    person_id = make_person(client, first_name="Ana", last_name="Torres", phone="+51987654321")
    conversation_id = make_conversation(client, person_id)
    add_message(session_factory, conversation_id, 3, "primero")
    add_message(session_factory, conversation_id, 1, "x" * 300, inbound=True)
    with session_factory() as session:
        conversation = session.get(Conversation, conversation_id)
        conversation.last_message_at = now() - timedelta(hours=1)
        conversation.last_inbound_at = now() - timedelta(hours=1)
        session.commit()

    (item,) = inbox(client)["items"]
    assert (item["contact_name"], item["contact_phone"], item["external_contact_id"]) == ("Ana Torres", "+51987654321", "51987654321")
    assert item["last_message"]["content"] == "x" * 140  # vista previa recortada
    assert (item["last_message"]["direction"], item["last_message"]["message_type"]) == ("inbound", "text")
    assert item["reply_window_open"] is True and item["reply_window_expires_at"] is not None


def test_the_reply_window_is_reported_closed_after_24_hours_or_without_inbound(client, session_factory):
    expired = active_conversation(client, session_factory, 2)
    never = active_conversation(client, session_factory, 1)
    with session_factory() as session:
        session.get(Conversation, expired).last_inbound_at = now() - timedelta(hours=25)
        session.commit()
    items = {item["id"]: item for item in inbox(client)["items"]}
    for conversation_id in (expired, never):
        assert items[conversation_id]["reply_window_open"] is False
        assert items[conversation_id]["reply_window_expires_at"] is None


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"limit": "x"}, {"cursor": "basura"}, {"cursor": "e30="}])
def test_invalid_pagination_parameters(client, params):
    assert_error(client.get(INBOX, params=params), 422)


def test_inbox_requires_the_conversation_read_permission(anon_client, session_factory):
    from tests.integration.auth_helpers import bearer, make_user, token_for

    user = make_user(session_factory, ["message.read"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    assert_error(anon_client.get(INBOX, headers=headers), 403)
    assert_error(anon_client.get(INBOX), 401)


# --- historial de mensajes ---------------------------------------------------------------------------------------------


def history_url(conversation_id: int) -> str:
    return f"{CONVERSATIONS}/{conversation_id}/history"


def test_history_starts_with_the_last_24_hours_in_chronological_order(client, session_factory):
    conversation_id = make_conversation(client)
    old = add_message(session_factory, conversation_id, 40, "viejo")
    first = add_message(session_factory, conversation_id, 10, "uno")
    second = add_message(session_factory, conversation_id, 2, "dos")
    page = ok(client.get(history_url(conversation_id)))
    assert [m["id"] for m in page["items"]] == [first, second] and old not in [m["id"] for m in page["items"]]
    assert page["has_more"] is True and page["next_cursor"]


def test_history_of_an_empty_conversation(client):
    conversation_id = make_conversation(client)
    assert ok(client.get(history_url(conversation_id))) == {"items": [], "next_cursor": None, "has_more": False}


def test_history_with_only_old_messages_leads_to_them_through_the_cursor(client, session_factory):
    conversation_id = make_conversation(client)
    ids = [add_message(session_factory, conversation_id, hours) for hours in (100, 60, 30)]
    first = ok(client.get(history_url(conversation_id)))
    assert first["items"] == [] and first["has_more"] is True
    page = ok(client.get(history_url(conversation_id), params={"cursor": first["next_cursor"]}))
    assert [m["id"] for m in page["items"]] == ids and page["has_more"] is False


@pytest.mark.parametrize("limit", [1, 2, 3, 7, 100])
def test_going_back_returns_every_message_once_with_each_page_in_chronological_order(client, session_factory, limit):
    conversation_id = make_conversation(client)
    expected = [add_message(session_factory, conversation_id, hours, f"m{hours}") for hours in (200, 90, 40, 26, 20, 6, 1)]
    items, pages = walk(client, history_url(conversation_id), limit)
    assert sorted(m["id"] for m in items) == sorted(expected) and len({m["id"] for m in items}) == len(expected)
    for page in pages:
        created = [m["created_at"] for m in page["items"]]
        assert created == sorted(created)
    newest_first = [m["id"] for page in pages for m in reversed(page["items"])]
    assert newest_first == list(reversed(expected))  # de la más reciente a la más antigua


def test_messages_created_at_the_same_instant_are_not_lost_between_pages(client, session_factory):
    conversation_id = make_conversation(client)
    instant = now() - timedelta(hours=1)
    ids = [add_message(session_factory, conversation_id, 0, f"m{i}", at=instant) for i in range(7)]
    items, _ = walk(client, history_url(conversation_id), 3)
    assert sorted(m["id"] for m in items) == sorted(ids)


def test_history_is_scoped_to_its_conversation(client, session_factory):
    a, b = make_conversation(client), make_conversation(client)
    mine = add_message(session_factory, a, 1)
    add_message(session_factory, b, 1)
    assert [m["id"] for m in ok(client.get(history_url(a)))["items"]] == [mine]


def test_history_includes_media_metadata(client, session_factory):
    from app.modules.conversations.services.message_service import MediaInfo

    conversation_id = make_conversation(client)
    with session_factory() as session:
        MessageService(session).record_inbound(
            conversation_id, "pie", "wamid.1", message_type="image",
            media=MediaInfo(mime_type="image/jpeg", file_name="a.jpg", external_media_id="M1"),
        )  # fmt: skip
    (message,) = ok(client.get(history_url(conversation_id)))["items"]
    assert message["media"]["mime_type"] == "image/jpeg" and message["media"]["is_stored"] is False


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"cursor": "basura"}])
def test_history_rejects_invalid_pagination(client, params):
    assert_error(client.get(history_url(make_conversation(client)), params=params), 422)


def test_history_of_a_missing_conversation(client):
    assert_error(client.get(history_url(999)), 404)
    assert_error(client.get(history_url(0)), 422)


# --- índices ---------------------------------------------------------------------------------------------------------------


def plan(session_factory, sql: str) -> str:
    with session_factory() as session:
        return " ".join(str(row[3]) for row in session.execute(text("EXPLAIN QUERY PLAN " + sql)).all())


def test_history_and_inbox_queries_use_their_indexes(client, session_factory):
    history = plan(
        session_factory,
        "SELECT id FROM message WHERE conversation_id = 1 AND created_at < '2026-01-01' "
        "ORDER BY created_at DESC, id DESC LIMIT 31",
    )
    assert "ix_message_conversation_id_created_at_id" in history and "TEMP B-TREE" not in history
    inbox_plan = plan(
        session_factory,
        "SELECT id FROM conversation WHERE last_message_at < '2026-01-01' ORDER BY last_message_at DESC, id DESC LIMIT 31",
    )
    assert "ix_conversation_last_message_at_id" in inbox_plan and "TEMP B-TREE" not in inbox_plan
