from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.modules.conversations.repositories.assignment_repository import AssignmentRepository
from tests.integration.helpers import (
    assert_error,
    make_conversation,
    make_staff,
    ok,
    set_employment_status,
)

CONVERSATIONS = "/api/v1/conversations"


def when(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def url(conversation_id):
    return f"{CONVERSATIONS}/{conversation_id}/assignments"


def assign(client, conversation_id, staff_id):
    return client.post(url(conversation_id), json={"staff_member_id": staff_id})


def history(client, conversation_id):
    return ok(client.get(url(conversation_id)))


def test_assign_to_an_active_staff_member(client):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    result = ok(assign(client, conversation_id, staff_id), 201)
    assert (result["conversation_id"], result["staff_member_id"], result["ended_at"]) == (conversation_id, staff_id, None)
    assert result["assigned_at"]


def test_missing_ids_and_invalid_payload(client):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    assert_error(assign(client, 999, staff_id), 404)
    assert_error(assign(client, conversation_id, 999), 422)
    assert_error(client.get(url(999)), 404)
    for payload in ({}, {"staff_member_id": 0}, {"staff_member_id": "x"}, {"staff_member_id": 1, "assigned_at": "x"},
                    {"staff_member_id": 1, "ended_at": None}, {"staff_member_id": 1, "id": 3}):
        assert_error(client.post(url(conversation_id), json=payload), 422)


def test_ineligible_staff_cannot_receive_assignments(client, session_factory):
    conversation_id = make_conversation(client)
    inactive_record, inactive_person = make_staff(client), make_staff(client)
    client.patch(f"/api/v1/staff/{inactive_record}/status", json={"is_active": False})
    person_id = client.get(f"/api/v1/staff/{inactive_person}").json()["data"]["result"]["person_id"]
    client.patch(f"/api/v1/persons/{person_id}/status", json={"is_active": False})
    terminated, on_leave = make_staff(client), make_staff(client)
    set_employment_status(session_factory, terminated, "terminated")
    set_employment_status(session_factory, on_leave, "on_leave")
    for staff_id in (inactive_record, inactive_person, terminated, on_leave):
        assert_error(assign(client, conversation_id, staff_id), 409)
    assert history(client, conversation_id) == []


def test_a_closed_conversation_cannot_be_assigned(client):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    client.patch(f"{CONVERSATIONS}/{conversation_id}/status", json={"status": "closed"})
    assert_error(assign(client, conversation_id, staff_id), 409)


def test_repeating_the_same_assignment_is_idempotent(client, session_factory):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    first = ok(assign(client, conversation_id, staff_id), 201)
    again = ok(assign(client, conversation_id, staff_id), 200)
    assert again["id"] == first["id"] and again["ended_at"] is None
    assert len(history(client, conversation_id)) == 1


def test_transfer_preserves_history_and_messages(client):
    conversation_id, first, second = make_conversation(client), make_staff(client), make_staff(client)
    client.post(f"{CONVERSATIONS}/{conversation_id}/messages", json={"content": "Hola", "sender_type": "ai"})
    a = ok(assign(client, conversation_id, first), 201)
    b = ok(assign(client, conversation_id, second), 201)
    items = history(client, conversation_id)
    assert [i["id"] for i in items] == [a["id"], b["id"]]
    assert items[0]["ended_at"] is not None and when(items[0]["ended_at"]) >= when(items[0]["assigned_at"])
    assert items[1]["ended_at"] is None and items[1]["staff_member_id"] == second
    assert ok(client.get(f"{CONVERSATIONS}/{conversation_id}/messages"))["total"] == 1
    # Transferir de vuelta conserva las tres filas históricas.
    ok(assign(client, conversation_id, first), 201)
    assert len(history(client, conversation_id)) == 3


def test_transfer_is_atomic_if_the_new_assignment_fails(client, monkeypatch):
    conversation_id, first, second = make_conversation(client), make_staff(client), make_staff(client)
    ok(assign(client, conversation_id, first), 201)
    original_add = AssignmentRepository.add

    def failing_add(self, assignment):
        if assignment.id is None:  # solo la inserción de la nueva asignación
            raise IntegrityError("INSERT", {}, Exception("fallo simulado"))
        return original_add(self, assignment)

    monkeypatch.setattr(AssignmentRepository, "add", failing_add)
    assert_error(assign(client, conversation_id, second), 409)
    monkeypatch.undo()
    items = history(client, conversation_id)
    assert len(items) == 1 and items[0]["staff_member_id"] == first and items[0]["ended_at"] is None  # no quedó cerrada


def test_the_partial_unique_index_protects_against_two_active_assignments(client, session_factory):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    ok(assign(client, conversation_id, staff_id), 201)
    with session_factory() as session, pytest.raises(IntegrityError):
        session.execute(text("INSERT INTO conversation_assignment (conversation_id, staff_member_id) VALUES (:c, :s)"),
                        {"c": conversation_id, "s": staff_id})  # fmt: skip
        session.flush()
    with session_factory() as session:  # una asignación terminada sí puede coexistir con una activa
        session.execute(text("INSERT INTO conversation_assignment (conversation_id, staff_member_id, ended_at) "
                             "VALUES (:c, :s, CURRENT_TIMESTAMP)"), {"c": conversation_id, "s": staff_id})  # fmt: skip
        session.commit()


def test_concurrent_assignments_leave_a_single_active_one(client, monkeypatch):
    """Simula la carrera: la comprobación previa no ve la asignación activa y el índice parcial la rechaza."""
    conversation_id, first, second = make_conversation(client), make_staff(client), make_staff(client)
    ok(assign(client, conversation_id, first), 201)
    monkeypatch.setattr(AssignmentRepository, "get_active", lambda self, conversation_id: None)
    assert_error(assign(client, conversation_id, second), 409)
    monkeypatch.undo()
    active = [i for i in history(client, conversation_id) if i["ended_at"] is None]
    assert len(active) == 1 and active[0]["staff_member_id"] == first


def test_ending_an_assignment_keeps_the_conversation_open_and_the_messages(client):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    client.post(f"{CONVERSATIONS}/{conversation_id}/messages", json={"content": "Hola", "sender_type": "staff"})
    assignment = ok(assign(client, conversation_id, staff_id), 201)
    ended = ok(client.patch(f"/api/v1/conversation-assignments/{assignment['id']}/end"))
    assert ended["ended_at"] is not None and when(ended["ended_at"]) >= when(ended["assigned_at"])
    assert ok(client.get(f"{CONVERSATIONS}/{conversation_id}"))["status"] == "open"
    assert ok(client.get(f"{CONVERSATIONS}/{conversation_id}/messages"))["total"] == 1
    assert len(history(client, conversation_id)) == 1  # el historial se conserva
    # Tras terminar, se puede volver a asignar (la anterior ya no está activa).
    assert assign(client, conversation_id, staff_id).status_code == 201


def test_ending_twice_or_unknown_assignment(client):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    assignment_id = ok(assign(client, conversation_id, staff_id), 201)["id"]
    end_url = f"/api/v1/conversation-assignments/{assignment_id}/end"
    ok(client.patch(end_url))
    assert_error(client.patch(end_url), 409)
    assert_error(client.patch("/api/v1/conversation-assignments/999/end"), 404)
    assert_error(client.patch("/api/v1/conversation-assignments/0/end"), 422)


def test_closing_the_conversation_ends_the_active_assignment_and_keeps_the_history(client):
    conversation_id, staff_id = make_conversation(client), make_staff(client)
    ok(assign(client, conversation_id, staff_id), 201)
    client.patch(f"{CONVERSATIONS}/{conversation_id}/status", json={"status": "closed"})
    items = history(client, conversation_id)
    assert len(items) == 1 and items[0]["ended_at"] is not None
    assert when(items[0]["ended_at"]) >= when(items[0]["assigned_at"])
    client.patch(f"{CONVERSATIONS}/{conversation_id}/status", json={"status": "open"})
    assert [i["ended_at"] is not None for i in history(client, conversation_id)] == [True]  # reabrir no reasigna


def test_staff_member_conversations_lists_only_current_assignments(client):
    staff_id, other = make_staff(client), make_staff(client)
    c1, c2, c3 = make_conversation(client), make_conversation(client), make_conversation(client)
    ok(assign(client, c1, staff_id), 201)
    ok(assign(client, c2, staff_id), 201)
    ok(assign(client, c3, other), 201)
    ok(assign(client, c1, other), 201)  # c1 se transfiere: deja de estar asignada a staff_id

    def listing(who, **params):
        return ok(client.get(f"/api/v1/staff-members/{who}/conversations", params=params))

    mine = listing(staff_id)
    assert [c["id"] for c in mine["items"]] == [c2] and mine["total"] == 1
    assert mine["items"][0]["assignment_id"] and mine["items"][0]["assigned_at"] and mine["items"][0]["channel"] == "whatsapp"
    assert listing(other)["total"] == 2
    assert listing(other, status="open")["total"] == 2 and listing(other, status="closed")["total"] == 0
    assert listing(other, channel="whatsapp")["total"] == 2
    client.patch(f"{CONVERSATIONS}/{c2}/status", json={"status": "closed"})
    assert listing(staff_id)["total"] == 0  # el cierre terminó la asignación
    assert len(listing(other, page=2, page_size=1)["items"]) == 1
    assert_error(client.get("/api/v1/staff-members/999/conversations"), 404)
    for params in ({"status": "x"}, {"channel": "sms"}, {"page": 0}):
        assert_error(client.get(f"/api/v1/staff-members/{staff_id}/conversations", params=params), 422)


def test_assignment_table_has_no_extra_columns(client, session_factory):
    with session_factory() as session:
        columns = {row[1] for row in session.execute(text("PRAGMA table_info(conversation_assignment)")).all()}
    assert columns == {"id", "conversation_id", "staff_member_id", "assigned_at", "ended_at"}
