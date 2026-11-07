import pytest
from sqlalchemy import text

from app.modules.conversations.services.message_service import MessageService
from tests.integration.helpers import assert_error, make_conversation, ok, queue_message

CONVERSATIONS = "/api/v1/conversations"


def url(conversation_id, message_id=None):
    base = f"{CONVERSATIONS}/{conversation_id}/messages"
    return base if message_id is None else f"{base}/{message_id}"


class _Queued:
    """Respuesta simulada con la forma de la API para un mensaje saliente ya puesto en cola."""

    status_code = 201

    def __init__(self, result):
        self._result = result

    def json(self):
        return {"error": False, "message": "", "data": {"result": self._result}, "code": 201}


def send(client, conversation_id, content="Hola", sender_type="ai"):
    """Pone un mensaje saliente en cola (el POST HTTP envía por WhatsApp: ver test_whatsapp_send_api.py)."""
    return _Queued(queue_message(client, conversation_id, content, sender_type))


def delivery(client, message_id, status, **extra):
    return client.patch(f"/api/v1/messages/{message_id}/delivery-status", json={"delivery_status": status, **extra})


def test_missing_conversation(client):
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
        elsewhere, created3 = service.record_inbound(other, "Hola", "wamid.1")  # el wamid es único globalmente
        assert (created1, created2, created3) == (True, False, False)
        assert again.id == first.id and elsewhere.id == first.id
    assert ok(client.get(url(conversation_id)))["total"] == 1
    assert ok(client.get(url(other)))["total"] == 0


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
