"""Webhook de Meta: verificación, firma, mensajes entrantes, multimedia, idempotencia y estados."""

import logging
import time

import pytest

from app.main import app
from app.modules.conversations.services.message_service import MessageService
from app.modules.whatsapp.whatsapp_dependencies import get_whatsapp_settings
from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError
from tests.integration.fakes import (
    APP_SECRET,
    VERIFY_TOKEN,
    contact,
    dumps,
    inbound_media,
    inbound_text,
    PHONE_NUMBER_ID,
    make_settings,
    sign,
    status_event,
    webhook_payload,
)
from tests.integration.helpers import assert_error, make_person, ok

WEBHOOK = "/api/v1/webhooks/whatsapp"
CONVERSATIONS = "/api/v1/conversations"
WA_ID = "51987654321"


def post(client, payload=None, secret=APP_SECRET, signature=None, raw=None):
    body = raw if raw is not None else dumps(payload)
    headers = {"Content-Type": "application/json"}
    if signature != "omit":
        headers["X-Hub-Signature-256"] = signature or sign(body, secret)
    return client.post(WEBHOOK, content=body, headers=headers)


def deliver(client, messages=None, statuses=None, contacts="default", **kwargs):
    contacts = [contact()] if contacts == "default" else contacts
    return ok(post(client, webhook_payload(messages=messages, statuses=statuses, contacts=contacts, **kwargs)))


def conversations(client) -> list[dict]:
    return ok(client.get(CONVERSATIONS))["items"]


def messages_of(client, conversation_id) -> list[dict]:
    return ok(client.get(f"{CONVERSATIONS}/{conversation_id}/messages"))["items"]


def outbound_with_wamid(session_factory, conversation_id, wamid) -> int:
    with session_factory() as session:
        service = MessageService(session)
        message = service.create_outbound(conversation_id, "Hola", "staff")
        service.mark_accepted(message, wamid)
        return message.id


def override_settings(**overrides):
    app.dependency_overrides[get_whatsapp_settings] = lambda: make_settings(**overrides)


# --- verificación -----------------------------------------------------------------------------------------


def test_verification_echoes_the_challenge_as_plain_text(client):
    params = {"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "1158201444"}
    response = client.get(WEBHOOK, params=params)
    assert response.status_code == 200 and response.text == "1158201444"
    assert response.headers["content-type"].startswith("text/plain")


@pytest.mark.parametrize(
    "params",
    [
        {"hub.mode": "subscribe", "hub.verify_token": "otro", "hub.challenge": "1"},
        {"hub.mode": "unsubscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "1"},
        {"hub.mode": "subscribe", "hub.challenge": "1"},
        {"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN},
        {},
    ],
)
def test_verification_is_rejected_with_a_wrong_token_or_incomplete_request(client, params):
    assert_error(client.get(WEBHOOK, params=params), 403)


def test_verification_and_reception_need_the_integration_to_be_configured(client):
    override_settings(whatsapp_verify_token="", whatsapp_app_secret="")
    params = {"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"}
    assert_error(client.get(WEBHOOK, params=params), 503)
    assert_error(post(client, webhook_payload(messages=[inbound_text("wamid.1")], contacts=[contact()])), 503)
    assert conversations(client) == []


def test_webhook_endpoints_do_not_require_a_jwt(anon_client):
    params = {"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "7"}
    assert anon_client.get(WEBHOOK, params=params).text == "7"
    payload = webhook_payload(messages=[inbound_text("wamid.1")], contacts=[contact()])
    assert post(anon_client, payload).status_code == 200


# --- firma --------------------------------------------------------------------------------------------------


def test_requests_without_or_with_a_wrong_signature_are_rejected_and_store_nothing(client):
    payload = webhook_payload(messages=[inbound_text("wamid.1")], contacts=[contact()])
    assert_error(post(client, payload, signature="omit"), 403)
    assert_error(post(client, payload, secret="otro-secreto"), 403)
    assert_error(post(client, payload, signature="sha256=00"), 403)
    assert conversations(client) == []


def test_the_signature_covers_the_exact_raw_body(client):
    body = dumps(webhook_payload(messages=[inbound_text("wamid.1")], contacts=[contact()]))
    signature = sign(body)
    assert_error(post(client, raw=body + b" ", signature=signature), 403)
    assert post(client, raw=body, signature=signature).status_code == 200


def test_a_signed_payload_with_an_unexpected_shape_is_acknowledged_and_ignored(client):
    body = dumps({"object": 5, "entry": "x"})
    result = ok(post(client, raw=body))
    assert result["messages_processed"] == 0 and conversations(client) == []


# --- mensajes entrantes -----------------------------------------------------------------------------------------


def test_first_text_message_creates_person_conversation_and_message(client):
    sent_at = int(time.time()) - 30
    result = deliver(client, [inbound_text("wamid.A", "Quiero una cita", at=sent_at)])
    assert result == {"messages_processed": 1, "messages_duplicated": 0, "statuses_processed": 0}

    (conversation,) = conversations(client)
    assert (conversation["channel"], conversation["status"]) == ("whatsapp", "open")
    assert conversation["external_contact_id"] == WA_ID
    assert conversation["last_inbound_at"] is not None and conversation["last_message_at"] is not None

    person = ok(client.get(f"/api/v1/persons/{conversation['person_id']}"))
    assert (person["first_name"], person["phone_whatsapp"]) == ("Ana Torres", f"+{WA_ID}")
    assert person["phone"] is None

    (message,) = messages_of(client, conversation["id"])
    assert (message["direction"], message["sender_type"], message["delivery_status"]) == ("inbound", "person", "received")
    assert (message["message_type"], message["content"], message["external_message_id"]) == ("text", "Quiero una cita", "wamid.A")
    assert message["sent_at"] is not None and message["media"] is None


def test_the_contact_is_not_assumed_to_be_a_patient(client, session_factory):
    from sqlalchemy import text

    deliver(client, [inbound_text("wamid.A")])
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM patient")).scalar() == 0


def test_following_messages_reuse_the_open_conversation(client):
    deliver(client, [inbound_text("wamid.A", "uno")])
    deliver(client, [inbound_text("wamid.B", "dos")])
    (conversation,) = conversations(client)
    assert [m["content"] for m in messages_of(client, conversation["id"])] == ["uno", "dos"]


def test_a_known_person_with_the_same_phone_is_reused(client):
    person_id = make_person(client, first_name="Luis", last_name="Rojas", phone=f"+{WA_ID}")
    deliver(client, [inbound_text("wamid.A")])
    (conversation,) = conversations(client)
    assert conversation["person_id"] == person_id
    assert ok(client.get("/api/v1/persons"))["total"] == 1


def test_a_known_person_is_found_by_phone_whatsapp(client):
    person_id = make_person(client, first_name="Luis", last_name="Rojas", phone="+51900000001", phone_whatsapp=f"+{WA_ID}")
    deliver(client, [inbound_text("wamid.A")])
    (conversation,) = conversations(client)
    assert conversation["person_id"] == person_id
    assert ok(client.get("/api/v1/persons"))["total"] == 1


def test_phone_whatsapp_wins_over_another_persons_phone(client):
    make_person(client, first_name="Otro", last_name="Contacto", phone=f"+{WA_ID}")
    wa_person = make_person(client, first_name="Luis", last_name="Rojas", phone_whatsapp=f"+{WA_ID}")
    deliver(client, [inbound_text("wamid.A")])
    assert conversations(client)[0]["person_id"] == wa_person


def test_after_closing_the_conversation_a_new_one_opens_for_the_same_person(client):
    deliver(client, [inbound_text("wamid.A")])
    (first,) = conversations(client)
    ok(client.patch(f"{CONVERSATIONS}/{first['id']}/status", json={"status": "closed"}))
    deliver(client, [inbound_text("wamid.B")])
    second = next(c for c in conversations(client) if c["id"] != first["id"])
    assert second["status"] == "open" and second["person_id"] == first["person_id"]
    assert ok(client.get("/api/v1/persons"))["total"] == 1


def test_contact_without_a_profile_name_gets_a_generic_one(client):
    deliver(client, [inbound_text("wamid.A")], contacts=[contact(name=None)])
    person_id = conversations(client)[0]["person_id"]
    assert ok(client.get(f"/api/v1/persons/{person_id}"))["first_name"] == "Contacto"


def test_a_contact_that_hides_their_number_is_identified_by_bsuid(client):
    bsuid = "PE.13491208655302741918"
    message = inbound_text("wamid.A", sender=None, from_user_id=bsuid)
    deliver(client, [message], contacts=[contact(wa_id=None, user_id=bsuid, name="Usuario Oculto")])
    (conversation,) = conversations(client)
    assert conversation["external_contact_id"] == bsuid
    person = ok(client.get(f"/api/v1/persons/{conversation['person_id']}"))
    assert person["phone"] is None and person["phone_whatsapp"] is None
    deliver(client, [inbound_text("wamid.B", sender=None, from_user_id=bsuid)], contacts=[contact(wa_id=None, user_id=bsuid)])
    assert len(conversations(client)) == 1


def test_a_message_without_any_contact_identifier_is_skipped(client):
    result = deliver(client, [inbound_text("wamid.A", sender=None)], contacts=[])
    assert result["messages_processed"] == 0 and conversations(client) == []


def test_message_types_not_handled_yet_are_kept_as_a_marker_and_open_the_window(client):
    video = {"from": WA_ID, "id": "wamid.V", "timestamp": str(int(time.time())), "type": "video", "video": {"id": "x"}}
    deliver(client, [video])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    assert message["message_type"] == "unsupported" and "video" in message["content"]
    assert conversation["last_inbound_at"] is not None


# --- idempotencia -------------------------------------------------------------------------------------------------


def test_the_same_event_delivered_twice_is_stored_once(client):
    payload = webhook_payload(messages=[inbound_text("wamid.A", "Hola")], contacts=[contact()])
    first, second = ok(post(client, payload)), ok(post(client, payload))
    assert (first["messages_processed"], second["messages_processed"], second["messages_duplicated"]) == (1, 0, 1)
    (conversation,) = conversations(client)
    assert len(messages_of(client, conversation["id"])) == 1


def test_a_redelivery_after_the_conversation_was_closed_does_not_open_a_new_one(client):
    payload = webhook_payload(messages=[inbound_text("wamid.A")], contacts=[contact()])
    ok(post(client, payload))
    (conversation,) = conversations(client)
    ok(client.patch(f"{CONVERSATIONS}/{conversation['id']}/status", json={"status": "closed"}))
    ok(post(client, payload))
    assert len(conversations(client)) == 1


def test_duplicates_inside_the_same_batch_are_stored_once(client):
    result = deliver(client, [inbound_text("wamid.A"), inbound_text("wamid.A")])
    assert (result["messages_processed"], result["messages_duplicated"]) == (1, 1)


# --- multimedia ---------------------------------------------------------------------------------------------------


def test_inbound_image_is_downloaded_to_r2_and_served_by_the_backend(client, whatsapp, storage):
    whatsapp.inbound_media["IMG1"] = (b"\xff\xd8\xff\xe0jpeg", "image/jpeg")
    deliver(client, [inbound_media("wamid.I", "image", "IMG1", "image/jpeg", caption="Mi muela")])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])

    assert (message["message_type"], message["content"]) == ("image", "Mi muela")
    media = message["media"]
    assert (media["mime_type"], media["file_size_bytes"], media["is_stored"]) == ("image/jpeg", 8, True)
    assert "storage_key" not in media and "external_media_id" not in media  # nada interno se expone

    (key,) = storage.objects
    assert key.startswith(f"whatsapp/conversations/{conversation['id']}/messages/{message['id']}/") and key.endswith(".jpg")
    assert storage.objects[key] == (b"\xff\xd8\xff\xe0jpeg", "image/jpeg")

    response = client.get(f"{CONVERSATIONS}/{conversation['id']}/messages/{message['id']}/media")
    assert response.status_code == 200 and response.content == b"\xff\xd8\xff\xe0jpeg"
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["content-disposition"].startswith("inline")


def test_inbound_audio_with_codec_parameters_is_accepted(client, whatsapp, storage):
    whatsapp.inbound_media["AUD1"] = (b"OggSdata", "audio/ogg; codecs=opus")
    deliver(client, [inbound_media("wamid.AU", "audio", "AUD1", "audio/ogg; codecs=opus", voice=True)])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    assert message["message_type"] == "audio" and message["content"] == ""
    assert message["media"]["mime_type"] == "audio/ogg" and message["media"]["is_stored"] is True
    assert next(iter(storage.objects)).endswith(".ogg")


def test_inbound_document_keeps_its_display_name_but_not_as_storage_key(client, whatsapp, storage):
    whatsapp.inbound_media["DOC1"] = (b"%PDF-1.7", "application/pdf")
    deliver(client, [inbound_media("wamid.D", "document", "DOC1", "application/pdf", filename="../../radiografia.pdf", caption="Informe")])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    assert message["media"]["file_name"] == "radiografia.pdf" and message["content"] == "Informe"
    assert all("radiografia" not in key and ".." not in key for key in storage.objects)
    response = client.get(f"{CONVERSATIONS}/{conversation['id']}/messages/{message['id']}/media")
    assert response.headers["content-disposition"].startswith("attachment")
    assert "radiografia.pdf" in response.headers["content-disposition"]


def test_media_with_an_unsupported_type_is_not_downloaded(client, whatsapp, storage):
    whatsapp.inbound_media["EXE"] = (b"MZ", "application/x-msdownload")
    deliver(client, [inbound_media("wamid.X", "document", "EXE", "application/x-msdownload", filename="a.exe")])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    assert message["message_type"] == "unsupported" and message["media"] is None
    assert storage.objects == {} and whatsapp.downloads == 0


def test_a_failed_download_keeps_the_message_and_is_retried_on_redelivery(client, whatsapp, storage):
    whatsapp.inbound_media["IMG1"] = (b"\xff\xd8\xff-jpeg", "image/jpeg")
    whatsapp.media_error = WhatsAppApiError("caído", status=503)
    payload = webhook_payload(messages=[inbound_media("wamid.I", "image", "IMG1", "image/jpeg")], contacts=[contact()])

    assert ok(post(client, payload))["messages_processed"] == 1  # el webhook confirma igualmente
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    assert message["media"]["is_stored"] is False and storage.objects == {}

    whatsapp.media_error = None  # Meta reintenta la entrega y se recupera el adjunto
    assert ok(post(client, payload))["messages_duplicated"] == 1
    (message,) = messages_of(client, conversation["id"])
    assert message["media"]["is_stored"] is True and len(storage.objects) == 1
    assert len(messages_of(client, conversation["id"])) == 1


def test_a_pending_file_is_fetched_lazily_when_requested(client, whatsapp, storage):
    whatsapp.inbound_media["DOC1"] = (b"%PDF-1.4", "application/pdf")
    whatsapp.media_error = WhatsAppApiError("caído", status=503)
    deliver(client, [inbound_media("wamid.D", "document", "DOC1", "application/pdf", filename="a.pdf")])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    url = f"{CONVERSATIONS}/{conversation['id']}/messages/{message['id']}/media"

    assert_error(client.get(url), 409)  # sigue sin poder recuperarse
    whatsapp.media_error = None
    assert client.get(url).content == b"%PDF-1.4"
    assert client.get(url).content == b"%PDF-1.4" and whatsapp.downloads == 1  # la segunda sale de R2


def test_an_expired_media_id_is_reported_as_unavailable(client, whatsapp):
    deliver(client, [inbound_media("wamid.I", "image", "GONE", "image/jpeg")])  # Meta ya no lo tiene
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    assert_error(client.get(f"{CONVERSATIONS}/{conversation['id']}/messages/{message['id']}/media"), 409)


def test_files_over_the_size_limit_are_not_stored(client, whatsapp, storage):
    whatsapp.inbound_media["BIG"] = (b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024), "image/jpeg")
    deliver(client, [inbound_media("wamid.B", "image", "BIG", "image/jpeg")])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    assert message["media"]["is_stored"] is False and storage.objects == {} and whatsapp.downloads == 0


def test_media_endpoint_edge_cases(client):
    deliver(client, [inbound_text("wamid.T")])
    (conversation,) = conversations(client)
    (message,) = messages_of(client, conversation["id"])
    base = f"{CONVERSATIONS}/{conversation['id']}/messages"
    assert_error(client.get(f"{base}/{message['id']}/media"), 404)  # sin adjunto
    assert_error(client.get(f"{base}/999/media"), 404)
    other = ok(client.post(CONVERSATIONS, json={"person_id": make_person(client), "channel": "whatsapp"}), 201)["id"]
    assert_error(client.get(f"{CONVERSATIONS}/{other}/messages/{message['id']}/media"), 404)  # otra conversación


# --- estados ----------------------------------------------------------------------------------------------------------


@pytest.fixture
def outbound(client, session_factory):
    deliver(client, [inbound_text("wamid.in")])
    (conversation,) = conversations(client)
    return outbound_with_wamid(session_factory, conversation["id"], "wamid.out"), conversation["id"]


def status_of(client, conversation_id, message_id) -> str:
    return ok(client.get(f"{CONVERSATIONS}/{conversation_id}/messages/{message_id}"))["delivery_status"]


def test_status_updates_follow_sent_delivered_read(client, outbound):
    message_id, conversation_id = outbound
    assert status_of(client, conversation_id, message_id) == "sent"
    for status in ("delivered", "read"):
        result = deliver(client, statuses=[status_event("wamid.out", status)], messages=None)
        assert result["statuses_processed"] == 1
        assert status_of(client, conversation_id, message_id) == status


def test_repeated_and_out_of_order_statuses_never_degrade(client, outbound):
    message_id, conversation_id = outbound
    deliver(client, statuses=[status_event("wamid.out", "read")])
    for status in ("delivered", "sent", "read", "failed"):
        deliver(client, statuses=[status_event("wamid.out", status)])
        assert status_of(client, conversation_id, message_id) == "read"


def test_played_voice_notes_count_as_read(client, outbound):
    message_id, conversation_id = outbound
    deliver(client, statuses=[status_event("wamid.out", "played")])
    assert status_of(client, conversation_id, message_id) == "read"


def test_a_failed_status_marks_the_message_failed_and_logs_only_code_and_title(client, outbound, caplog):
    message_id, conversation_id = outbound
    errors = [{"code": 131049, "title": "Mensaje no entregado", "error_data": {"details": "Teléfono 51987654321"}}]
    with caplog.at_level("ERROR"):
        deliver(client, statuses=[status_event("wamid.out", "failed", errors=errors)])
    assert status_of(client, conversation_id, message_id) == "failed"
    record = next(r for r in caplog.records if getattr(r, "event", "") == "whatsapp.delivery_failed")
    assert (record.error_code, record.error_title) == (131049, "Mensaje no entregado")
    assert "51987654321" not in caplog.text


def test_a_late_event_cannot_revive_a_failed_message(client, outbound):
    message_id, conversation_id = outbound
    deliver(client, statuses=[status_event("wamid.out", "failed")])
    deliver(client, statuses=[status_event("wamid.out", "delivered")])
    assert status_of(client, conversation_id, message_id) == "failed"


def test_statuses_for_unknown_or_inbound_messages_are_acknowledged_and_ignored(client, outbound):
    _, conversation_id = outbound
    assert deliver(client, statuses=[status_event("wamid.desconocido", "delivered")])["statuses_processed"] == 1
    deliver(client, statuses=[status_event("wamid.in", "read")])
    inbound = next(m for m in messages_of(client, conversation_id) if m["direction"] == "inbound")
    assert inbound["delivery_status"] == "received"


def test_unknown_status_values_are_ignored(client, outbound):
    message_id, conversation_id = outbound
    deliver(client, statuses=[status_event("wamid.out", "deleted")])
    assert status_of(client, conversation_id, message_id) == "sent"


# --- otros eventos ---------------------------------------------------------------------------------------------------


def test_events_for_another_phone_number_or_field_are_ignored(client):
    deliver(client, [inbound_text("wamid.A")], phone_number_id="OTRO-NUMERO")
    deliver(client, [inbound_text("wamid.B")], field="message_template_status_update")
    assert conversations(client) == []
    payload = webhook_payload(messages=[inbound_text("wamid.C")], contacts=[contact()])
    payload["object"] = "instagram"
    assert ok(post(client, payload))["messages_processed"] == 0 and conversations(client) == []


def test_a_failure_in_one_message_does_not_lose_the_others_and_asks_meta_to_retry(client, monkeypatch):
    original = MessageService.record_inbound

    def flaky(self, conversation_id, content, external_message_id=None, *args, **kwargs):
        if external_message_id == "wamid.bad":
            raise RuntimeError("fallo simulado")
        return original(self, conversation_id, content, external_message_id, *args, **kwargs)

    monkeypatch.setattr(MessageService, "record_inbound", flaky)
    payload = webhook_payload(messages=[inbound_text("wamid.bad"), inbound_text("wamid.good", "bien")], contacts=[contact()])
    assert_error(post(client, payload), 500)  # 500: Meta reintenta el lote completo

    monkeypatch.undo()
    (conversation,) = conversations(client)
    assert [m["external_message_id"] for m in messages_of(client, conversation["id"])] == ["wamid.good"]
    ok(post(client, payload))  # el reintento completa lo pendiente sin duplicar lo ya guardado
    assert [m["external_message_id"] for m in messages_of(client, conversation["id"])] == ["wamid.good", "wamid.bad"]


# --- trazabilidad: cada evento deja huella en los logs ------------------------------------------------------------


def events(caplog) -> list[str]:
    return [getattr(record, "event", None) for record in caplog.records if getattr(record, "event", None)]


def test_a_delivered_message_and_status_leave_a_trace_in_the_logs(client, caplog):
    """Formato real de Meta: `from_user_id`, `internal_1p_only_data`, `pricing`, contacto con `username`."""
    message = inbound_text("wamid.REAL1", body="Hola", from_user_id="PE.1067794252949697")
    message["internal_1p_only_data"] = {"account_context": {"cs_id": "1"}}
    message["from_logical_id"] = "30091195195510"
    status = status_event("wamid.OUT1", "read")
    status["pricing"] = {"billable": True, "category": "utility"}
    status["internal_1p_only_data"] = {"webhook_extra_data": "x"}
    with caplog.at_level(logging.INFO):
        deliver(client, messages=[message], statuses=[status], contacts=[contact(user_id="PE.1067794252949697")])
    seen = events(caplog)
    for expected in ("whatsapp.webhook_received", "whatsapp.message_received", "whatsapp.status_received", "whatsapp.webhook_processed"):
        assert expected in seen, seen
    processed = next(r for r in caplog.records if getattr(r, "event", "") == "whatsapp.webhook_processed")
    assert (processed.messages_processed, processed.failures) == (1, 0)


def test_rejections_and_misconfiguration_are_logged_without_leaking_secrets(client, caplog):
    payload = webhook_payload(messages=[inbound_text("wamid.1")], contacts=[contact()])
    with caplog.at_level(logging.INFO):
        assert_error(post(client, payload, secret="otro-secreto"), 403)
        post(client, webhook_payload(messages=[inbound_text("wamid.2")], phone_number_id="OTRO-ID", contacts=[contact()]))
    seen = events(caplog)
    assert "whatsapp.signature_rejected" in seen and "whatsapp.foreign_number" in seen
    foreign = next(r for r in caplog.records if getattr(r, "event", "") == "whatsapp.foreign_number")
    assert (foreign.received_phone_number_id, foreign.expected_phone_number_id) == ("OTRO-ID", PHONE_NUMBER_ID)
    everything = " ".join(str(record.__dict__) for record in caplog.records)
    assert APP_SECRET not in everything and "otro-secreto" not in everything and "sha256=" not in everything


def test_unconfigured_integration_and_verification_are_logged(client, caplog):
    params = {"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "9"}
    with caplog.at_level(logging.INFO):
        assert client.get(WEBHOOK, params=params).status_code == 200
        override_settings(whatsapp_verify_token="", whatsapp_app_secret="")
        assert_error(client.get(WEBHOOK, params=params), 503)
    seen = events(caplog)
    assert "whatsapp.verified" in seen and "whatsapp.not_configured" in seen
