import pytest
from sqlalchemy import text

from app.modules.conversations.services.message_service import MessageService
from tests.integration.helpers import assert_error, make_conversation, ok

CONVERSATIONS = "/api/v1/conversations"


def url(conversation_id, message_id=None):
    base = f"{CONVERSATIONS}/{conversation_id}/messages"
    return base if message_id is None else f"{base}/{message_id}"


def send(client, conversation_id, content="Hola", sender_type="ai"):
    return client.post(url(conversation_id), json={"content": content, "sender_type": sender_type})


def delivery(client, message_id, status, **extra):
    return client.patch(f"/api/v1/messages/{message_id}/delivery-status", json={"delivery_status": status, **extra})


def test_create_outbound_message_is_queued_without_sent_at(client):
    conversation_id = make_conversation(client)
    result = ok(send(client, conversation_id, "  Su cita es mañana  ", "staff"), 201)
    assert (result["direction"], result["sender_type"], result["message_type"]) == ("outbound", "staff", "text")
    assert result["content"] == "Su cita es mañana"
    assert (result["delivery_status"], result["sent_at"], result["external_message_id"]) == ("queued", None, None)
    assert result["conversation_id"] == conversation_id
    assert result["created_at"] and result["updated_at"]


@pytest.mark.parametrize("sender", ["ai", "staff"])
def test_outbound_senders(client, sender):
    assert send(client, make_conversation(client), sender_type=sender).status_code == 201


@pytest.mark.parametrize(
    "payload",
    [{"content": "x", "sender_type": "person"}, {"content": "x", "sender_type": "bot"}, {"content": "x"},
     {"sender_type": "ai"}, {"content": "", "sender_type": "ai"}, {"content": "   ", "sender_type": "ai"},
     {"content": None, "sender_type": "ai"}, {"content": "x" * 4097, "sender_type": "ai"},
     {"content": "x", "sender_type": "ai", "direction": "inbound"},
     {"content": "x", "sender_type": "ai", "delivery_status": "read"},
     {"content": "x", "sender_type": "ai", "message_type": "image"},
     {"content": "x", "sender_type": "ai", "id": 1},
     {"content": "x", "sender_type": "ai", "external_message_id": "abc"},
     {"content": "x", "sender_type": "ai", "sent_at": "2026-01-01T00:00:00Z"}],
)  # fmt: skip
def test_clients_cannot_control_server_managed_fields(client, payload):
    assert_error(client.post(url(make_conversation(client)), json=payload), 422)


def test_content_of_exactly_the_maximum_length_is_accepted(client):
    assert send(client, make_conversation(client), "x" * 4096).status_code == 201


def test_missing_conversation(client):
    assert_error(send(client, 999), 404)
    assert_error(client.get(url(999)), 404)
    assert_error(client.get(url(0)), 422)


def test_list_is_scoped_to_the_conversation_and_ordered(client):
    a, b = make_conversation(client), make_conversation(client)
    first = ok(send(client, a, "uno"), 201)["id"]
    ok(send(client, b, "otra conversación"), 201)
    second = ok(send(client, a, "dos", "staff"), 201)["id"]
    items = ok(client.get(url(a)))["items"]
    assert [m["content"] for m in items] == ["uno", "dos"]
    assert [m["id"] for m in ok(client.get(url(a), params={"order": "desc"}))["items"]] == [second, first]
    assert ok(client.get(url(a)))["total"] == 2 and ok(client.get(url(b)))["total"] == 1


def test_list_filters_and_pagination(client):
    conversation_id = make_conversation(client)
    for sender in ("ai", "staff", "ai"):
        send(client, conversation_id, sender_type=sender)

    def total(**params):
        return ok(client.get(url(conversation_id), params=params))["total"]

    assert total(sender_type="ai") == 2 and total(sender_type="staff") == 1 and total(sender_type="person") == 0
    assert total(direction="outbound") == 3 and total(direction="inbound") == 0
    assert total(delivery_status="queued") == 3 and total(delivery_status="read") == 0
    assert len(ok(client.get(url(conversation_id), params={"page": 2, "page_size": 2}))["items"]) == 1
    for params in ({"direction": "x"}, {"sender_type": "x"}, {"delivery_status": "x"}, {"order": "up"}, {"page": 0}):
        assert_error(client.get(url(conversation_id), params=params), 422)


def test_get_message_respects_the_conversation(client):
    a, b = make_conversation(client), make_conversation(client)
    message_id = ok(send(client, a), 201)["id"]
    assert ok(client.get(url(a, message_id)))["id"] == message_id
    assert_error(client.get(url(b, message_id)), 404)  # existe, pero en otra conversación
    assert_error(client.get(url(a, 999)), 404)


def test_message_content_cannot_be_edited(client):
    conversation_id = make_conversation(client)
    message_id = ok(send(client, conversation_id), 201)["id"]
    for method in ("patch", "put", "delete"):
        assert getattr(client, method)(url(conversation_id, message_id)).status_code == 405
    assert client.patch(f"/api/v1/messages/{message_id}", json={"content": "x"}).status_code in (404, 405)


# --- mensajes entrantes (los crea el webhook; aquí se prueba el servicio) -----------------------


def test_inbound_message_is_persisted_before_any_processing(client, session_factory):
    conversation_id = make_conversation(client)
    with session_factory() as session:
        message, created = MessageService(session).record_inbound(conversation_id, "Quiero una cita", "wamid.1")
        assert created is True
    stored = ok(client.get(url(conversation_id, message.id)))
    assert (stored["direction"], stored["sender_type"], stored["delivery_status"]) == ("inbound", "person", "received")
    assert stored["content"] == "Quiero una cita" and stored["external_message_id"] == "wamid.1"
    assert stored["sent_at"] is not None


def test_reprocessing_the_same_inbound_event_does_not_duplicate(client, session_factory):
    conversation_id = make_conversation(client)
    other = make_conversation(client)
    with session_factory() as session:
        service = MessageService(session)
        first, created1 = service.record_inbound(conversation_id, "Hola", "wamid.1")
        again, created2 = service.record_inbound(conversation_id, "Hola", "wamid.1")
        elsewhere, created3 = service.record_inbound(other, "Hola", "wamid.1")  # otra conversación: otro ámbito
        assert (created1, created2, created3) == (True, False, True) and again.id == first.id
    assert ok(client.get(url(conversation_id)))["total"] == 1


def test_null_external_id_is_allowed_and_not_deduplicated(client, session_factory):
    conversation_id = make_conversation(client)
    with session_factory() as session:
        service = MessageService(session)
        service.record_inbound(conversation_id, "a")
        service.record_inbound(conversation_id, "b")
    assert ok(client.get(url(conversation_id)))["total"] == 2


# --- estado de entrega -------------------------------------------------------------------------


def test_delivery_flow_sets_sent_at_once(client):
    message_id = ok(send(client, make_conversation(client)), 201)["id"]
    sent = ok(delivery(client, message_id, "sent", occurred_at="2026-11-02T15:00:00-05:00"))
    assert sent["delivery_status"] == "sent" and sent["sent_at"].startswith("2026-11-02T20:00:00")
    delivered = ok(delivery(client, message_id, "delivered", occurred_at="2026-11-02T16:00:00-05:00"))
    assert delivered["delivery_status"] == "delivered" and delivered["sent_at"] == sent["sent_at"]
    assert ok(delivery(client, message_id, "read"))["delivery_status"] == "read"


def test_duplicated_and_out_of_order_events_are_tolerated(client):
    message_id = ok(send(client, make_conversation(client)), 201)["id"]
    ok(delivery(client, message_id, "delivered"))
    assert ok(delivery(client, message_id, "delivered"))["delivery_status"] == "delivered"  # duplicado
    assert ok(delivery(client, message_id, "sent"))["delivery_status"] == "delivered"  # atrasado, no degrada
    ok(delivery(client, message_id, "read"))
    assert ok(delivery(client, message_id, "delivered"))["delivery_status"] == "read"
    assert ok(delivery(client, message_id, "failed"))["delivery_status"] == "read"


def test_failed_is_terminal_and_has_no_sent_at(client):
    message_id = ok(send(client, make_conversation(client)), 201)["id"]
    failed = ok(delivery(client, message_id, "failed"))
    assert failed["delivery_status"] == "failed" and failed["sent_at"] is None
    assert ok(delivery(client, message_id, "sent"))["delivery_status"] == "failed"


def test_sent_then_failed(client):
    message_id = ok(send(client, make_conversation(client)), 201)["id"]
    ok(delivery(client, message_id, "sent"))
    assert ok(delivery(client, message_id, "failed"))["delivery_status"] == "failed"


def test_inbound_delivery_status_cannot_change(client, session_factory):
    conversation_id = make_conversation(client)
    with session_factory() as session:
        message, _ = MessageService(session).record_inbound(conversation_id, "Hola")
    assert_error(delivery(client, message.id, "read"), 409)


@pytest.mark.parametrize("status", ["received", "queued", "unknown", "", None, 1])
def test_invalid_delivery_status_values(client, status):
    message_id = ok(send(client, make_conversation(client)), 201)["id"]
    assert_error(delivery(client, message_id, status), 422)


def test_delivery_payload_validation_and_not_found(client):
    message_id = ok(send(client, make_conversation(client)), 201)["id"]
    assert_error(delivery(client, message_id, "sent", occurred_at="2026-11-02T15:00:00"), 422)  # sin zona horaria
    assert_error(client.patch(f"/api/v1/messages/{message_id}/delivery-status", json={}), 422)
    body = {"delivery_status": "sent", "content": "x"}
    assert_error(client.patch(f"/api/v1/messages/{message_id}/delivery-status", json=body), 422)
    assert_error(delivery(client, 999, "sent"), 404)
    assert_error(client.patch("/api/v1/messages/0/delivery-status", json={"delivery_status": "sent"}), 422)


def test_closing_a_conversation_keeps_its_messages(client):
    conversation_id = make_conversation(client)
    send(client, conversation_id)
    client.patch(f"{CONVERSATIONS}/{conversation_id}/status", json={"status": "closed"})
    assert ok(client.get(url(conversation_id)))["total"] == 1


def test_message_table_has_no_extra_columns(client, session_factory):
    send(client, make_conversation(client))
    with session_factory() as session:
        columns = {row[1] for row in session.execute(text("PRAGMA table_info(message)")).all()}
    assert columns == {"id", "conversation_id", "direction", "sender_type", "content", "message_type", "sent_at",
                       "delivery_status", "external_message_id", "created_at", "updated_at"}  # fmt: skip
