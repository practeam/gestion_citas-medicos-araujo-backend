"""Envío de mensajes por WhatsApp: texto, multimedia y plantillas, con la ventana de 24 horas."""

from datetime import datetime, timedelta, timezone

import pytest

from app.main import app
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.services.message_service import MessageService
from app.modules.whatsapp.clients.whatsapp_client import Recipient
from app.modules.whatsapp.whatsapp_dependencies import get_whatsapp_settings
from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError
from tests.integration.fakes import make_settings
from tests.integration.helpers import assert_error, make_conversation, make_person, ok

CONVERSATIONS = "/api/v1/conversations"
PHONE = "+51 987 654 321"
WA_ID = "51987654321"
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64
PDF = b"%PDF-1.7 contenido"

_n = {"value": 0}


def open_conversation(client, session_factory, phone=PHONE, window_open=True) -> int:
    """Conversación con una persona con teléfono; con `window_open` el contacto escribió hace un momento."""
    person_id = make_person(client, phone=phone) if phone else make_person(client)
    conversation_id = make_conversation(client, person_id)
    if window_open:
        _n["value"] += 1
        with session_factory() as session:
            MessageService(session).record_inbound(conversation_id, "Hola, quiero una cita", f"wamid.in.{_n['value']}")
    return conversation_id


def age_inbound(session_factory, conversation_id, hours: float) -> None:
    with session_factory() as session:
        conversation = session.get(Conversation, conversation_id)
        conversation.last_inbound_at = datetime.now(timezone.utc) - timedelta(hours=hours)
        session.commit()


def history(client, conversation_id) -> list[dict]:
    return ok(client.get(f"{CONVERSATIONS}/{conversation_id}/messages"))["items"]


def text(client, conversation_id, content="Su cita es mañana", **extra):
    return client.post(f"{CONVERSATIONS}/{conversation_id}/messages", json={"content": content, **extra})


def media(client, conversation_id, content=JPEG, name="foto.jpg", mime="image/jpeg", **data):
    return client.post(
        f"{CONVERSATIONS}/{conversation_id}/messages/media", files={"file": (name, content, mime)}, data=data
    )


def template(client, conversation_id, **overrides):
    body = {"template_name": "recordatorio_cita", "language_code": "es_PE", **overrides}
    return client.post(f"{CONVERSATIONS}/{conversation_id}/messages/template", json=body)


# --- texto -----------------------------------------------------------------------------------------------------


def test_text_is_registered_sent_to_meta_and_marked_sent(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    message = ok(text(client, conversation_id, "  Su cita es mañana  "), 201)

    assert (message["direction"], message["sender_type"], message["message_type"]) == ("outbound", "staff", "text")
    assert message["content"] == "Su cita es mañana"
    assert message["delivery_status"] == "sent" and message["sent_at"] is not None
    assert message["external_message_id"] == "wamid.out.1"
    assert whatsapp.sent == [{"kind": "text", "recipient": Recipient(wa_id=WA_ID), "body": "Su cita es mañana"}]
    assert [m["direction"] for m in history(client, conversation_id)] == ["inbound", "outbound"]


def test_the_sender_is_always_the_staff_whatever_the_client_says(client, session_factory):
    conversation_id = open_conversation(client, session_factory)
    assert ok(text(client, conversation_id, sender_type="ai"), 201)["sender_type"] == "staff"


@pytest.mark.parametrize(
    "extra",
    [{"sender_type": "person"}, {"sender_type": "bot"}, {"direction": "inbound"}, {"delivery_status": "read"},
     {"message_type": "image"}, {"id": 1}, {"external_message_id": "abc"}, {"sent_at": "2026-01-01T00:00:00Z"}],
)  # fmt: skip
def test_clients_cannot_control_server_managed_fields(client, session_factory, whatsapp, extra):
    conversation_id = open_conversation(client, session_factory)
    assert_error(text(client, conversation_id, **extra), 422)
    assert whatsapp.sent == []


@pytest.mark.parametrize("content", ["", "   ", None, "x" * 4097])
def test_invalid_text_is_rejected_before_anything_is_stored(client, session_factory, whatsapp, content):
    conversation_id = open_conversation(client, session_factory)
    assert_error(client.post(f"{CONVERSATIONS}/{conversation_id}/messages", json={"content": content}), 422)
    assert_error(client.post(f"{CONVERSATIONS}/{conversation_id}/messages", json={}), 422)
    assert len(history(client, conversation_id)) == 1 and whatsapp.sent == []


def test_text_of_exactly_the_maximum_length_is_accepted(client, session_factory):
    assert text(client, open_conversation(client, session_factory), "x" * 4096).status_code == 201


def test_missing_conversation(client):
    assert_error(text(client, 999), 404)
    assert_error(text(client, 0), 422)


# --- ventana de 24 horas --------------------------------------------------------------------------------------------


def test_free_text_needs_the_contact_to_have_written_first(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory, window_open=False)
    assert_error(text(client, conversation_id), 409)
    assert history(client, conversation_id) == [] and whatsapp.sent == []


def test_free_text_is_rejected_after_the_24_hour_window(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    age_inbound(session_factory, conversation_id, hours=24.5)
    assert_error(text(client, conversation_id), 409)
    assert_error(media(client, conversation_id), 409)
    assert len(history(client, conversation_id)) == 1 and whatsapp.sent == []


def test_free_text_is_accepted_just_inside_the_window(client, session_factory):
    conversation_id = open_conversation(client, session_factory)
    age_inbound(session_factory, conversation_id, hours=23.5)
    assert text(client, conversation_id).status_code == 201


def test_a_new_message_from_the_contact_reopens_the_window(client, session_factory):
    conversation_id = open_conversation(client, session_factory)
    age_inbound(session_factory, conversation_id, hours=30)
    assert_error(text(client, conversation_id), 409)
    with session_factory() as session:
        MessageService(session).record_inbound(conversation_id, "¿Hay respuesta?", "wamid.in.new")
    assert text(client, conversation_id).status_code == 201


def test_outbound_messages_do_not_reopen_the_window(client, session_factory):
    conversation_id = open_conversation(client, session_factory)
    age_inbound(session_factory, conversation_id, hours=25)
    ok(template(client, conversation_id), 201)
    assert_error(text(client, conversation_id), 409)


def test_meta_reporting_the_window_closed_is_translated_and_the_message_is_kept_as_failed(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.send_error = WhatsAppApiError("fuera de ventana", status=400, code=131047)
    assert_error(text(client, conversation_id), 409)
    assert history(client, conversation_id)[-1]["delivery_status"] == "failed"


# --- destinatario ------------------------------------------------------------------------------------------------------


def test_recipient_comes_from_the_conversation_contact_id(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    ok(text(client, conversation_id), 201)
    assert whatsapp.sent[0]["recipient"] == Recipient(wa_id=WA_ID)


def test_a_bsuid_contact_is_addressed_by_bsuid(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory, phone=None)
    with session_factory() as session:
        conversation = session.get(Conversation, conversation_id)
        conversation.external_contact_id = "PE.13491208655302741918"
        session.commit()
    ok(text(client, conversation_id), 201)
    assert whatsapp.sent[0]["recipient"] == Recipient(bsuid="PE.13491208655302741918")


def test_a_conversation_without_any_way_to_reach_the_contact_is_rejected(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory, phone=None)  # abierta por una persona sin teléfono
    assert_error(text(client, conversation_id), 422)  # la ventana está abierta, pero no hay destinatario
    assert whatsapp.sent == []


def test_the_person_phone_is_used_when_the_conversation_has_no_contact_id(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    with session_factory() as session:
        session.get(Conversation, conversation_id).external_contact_id = None
        session.commit()
    ok(text(client, conversation_id), 201)
    assert whatsapp.sent[0]["recipient"] == Recipient(wa_id=WA_ID)


def test_phone_whatsapp_is_used_instead_of_phone(client, session_factory, whatsapp):
    person_id = make_person(client, phone="+51 900 000 001", phone_whatsapp=PHONE)
    conversation_id = make_conversation(client, person_id)
    with session_factory() as session:
        MessageService(session).record_inbound(conversation_id, "Hola", "wamid.in.wa")
        session.get(Conversation, conversation_id).external_contact_id = None
        session.commit()
    ok(text(client, conversation_id), 201)
    assert whatsapp.sent[0]["recipient"] == Recipient(wa_id=WA_ID)


# --- errores del proveedor ------------------------------------------------------------------------------------------------


def test_a_meta_error_leaves_the_message_failed_and_traceable(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.send_error = WhatsAppApiError("rechazado", status=400, code=131030)
    assert_error(text(client, conversation_id), 502)
    failed = history(client, conversation_id)[-1]
    assert (failed["delivery_status"], failed["sent_at"], failed["external_message_id"]) == ("failed", None, None)


def test_after_a_failure_the_conversation_still_works(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.send_error = WhatsAppApiError("caído", status=503)
    assert_error(text(client, conversation_id), 502)
    whatsapp.send_error = None
    ok(text(client, conversation_id), 201)
    statuses = [m["delivery_status"] for m in history(client, conversation_id) if m["direction"] == "outbound"]
    assert statuses == ["failed", "sent"]


def test_sending_without_whatsapp_configuration_is_a_503_and_stores_nothing(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.configured = False
    assert_error(text(client, conversation_id), 503)
    assert_error(template(client, conversation_id), 503)
    assert_error(media(client, conversation_id), 503)
    assert len(history(client, conversation_id)) == 1


def test_error_responses_do_not_expose_provider_text(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.send_error = WhatsAppApiError("WhatsApp rechazó la solicitud (código 131030)", status=400, code=131030)
    body = assert_error(text(client, conversation_id), 502)
    assert "51987654321" not in str(body) and "token" not in str(body).lower()


# --- plantillas ---------------------------------------------------------------------------------------------------------------


def test_templates_can_be_sent_outside_the_24_hour_window(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory, window_open=False)
    components = [{"type": "body", "parameters": [{"type": "text", "text": "Ana"}]}]
    message = ok(template(client, conversation_id, components=components), 201)
    assert (message["message_type"], message["content"], message["delivery_status"]) == ("template", "recordatorio_cita", "sent")
    assert whatsapp.sent == [{
        "kind": "template", "recipient": Recipient(wa_id=WA_ID), "name": "recordatorio_cita",
        "language": "es_PE", "components": components,
    }]  # fmt: skip


@pytest.mark.parametrize(
    "overrides",
    [{"template_name": ""}, {"template_name": "Con Espacios"}, {"template_name": "MAYUSCULAS"}, {"language_code": "español"},
     {"language_code": "es-PE"}, {"components": "texto"}, {"components": [1]}, {"extra": "no"}, {"template_name": None}],
)  # fmt: skip
def test_invalid_templates_are_rejected(client, session_factory, whatsapp, overrides):
    conversation_id = open_conversation(client, session_factory)
    assert_error(template(client, conversation_id, **overrides), 422)
    assert whatsapp.sent == []


def test_template_errors_are_reported(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.send_error = WhatsAppApiError("no existe", status=404, code=132001)
    assert_error(template(client, conversation_id), 502)
    assert history(client, conversation_id)[-1]["delivery_status"] == "failed"


# --- multimedia -----------------------------------------------------------------------------------------------------------------


def test_image_is_stored_in_r2_uploaded_to_meta_and_sent_by_media_id(client, session_factory, whatsapp, storage):
    conversation_id = open_conversation(client, session_factory)
    message = ok(media(client, conversation_id, caption="  Su radiografía "), 201)

    assert (message["message_type"], message["content"], message["delivery_status"]) == ("image", "Su radiografía", "sent")
    assert message["media"] == {"id": message["media"]["id"], "mime_type": "image/jpeg", "file_name": "foto.jpg",
                                "file_size_bytes": len(JPEG), "is_stored": True}  # fmt: skip
    (key,) = storage.objects
    assert key.startswith(f"whatsapp/conversations/{conversation_id}/messages/{message['id']}/") and key.endswith(".jpg")
    assert "foto" not in key and storage.objects[key] == (JPEG, "image/jpeg")
    assert whatsapp.uploads == [{"content": JPEG, "mime_type": "image/jpeg", "filename": "foto.jpg"}]
    # El identificador de WhatsApp es el que devuelve la subida, no la clave de R2.
    assert whatsapp.sent[0]["media_id"] == "media.up.1" and whatsapp.sent[0]["caption"] == "Su radiografía"
    response = client.get(f"{CONVERSATIONS}/{conversation_id}/messages/{message['id']}/media")
    assert response.content == JPEG


def test_document_is_sent_with_its_file_name(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    message = ok(media(client, conversation_id, PDF, "../informe final.pdf", "application/pdf", caption="Resultados"), 201)
    assert message["message_type"] == "document" and message["media"]["file_name"] == "informe final.pdf"
    assert whatsapp.sent[0]["filename"] == "informe final.pdf" and whatsapp.sent[0]["kind"] == "document"


def test_audio_is_sent_without_a_name_or_caption(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    message = ok(media(client, conversation_id, b"OggSdatos", "nota.ogg", "audio/ogg"), 201)
    assert message["message_type"] == "audio" and message["content"] == ""


@pytest.mark.parametrize(
    ("content", "name", "mime"),
    [(b"MZ\x90", "virus.exe", "application/x-msdownload"),  # tipo no admitido
     (b"data", "video.mp4", "video/mp4"),  # tipo no admitido por esta fase
     (JPEG, "foto.png", "image/jpeg"),  # extensión que no corresponde
     (b"<html>", "foto.jpg", "image/jpeg"),  # el contenido no es una imagen
     (b"MZ\x90", "informe.pdf", "application/pdf"),  # el contenido no es un PDF
     (b"", "foto.jpg", "image/jpeg")],  # vacío
)  # fmt: skip
def test_invalid_files_are_rejected_and_nothing_is_stored_or_sent(client, session_factory, whatsapp, storage, content, name, mime):
    conversation_id = open_conversation(client, session_factory)
    assert_error(media(client, conversation_id, content, name, mime), 422)
    assert storage.objects == {} and whatsapp.uploads == [] and whatsapp.sent == []
    assert len(history(client, conversation_id)) == 1


def test_an_image_over_5_mb_is_rejected(client, session_factory, whatsapp, storage):
    conversation_id = open_conversation(client, session_factory)
    big = JPEG + b"0" * (5 * 1024 * 1024)
    assert_error(media(client, conversation_id, big, "grande.jpg", "image/jpeg"), 422)
    assert storage.objects == {} and whatsapp.sent == []


def test_the_file_part_is_required_and_the_caption_is_bounded(client, session_factory):
    conversation_id = open_conversation(client, session_factory)
    assert_error(client.post(f"{CONVERSATIONS}/{conversation_id}/messages/media", data={"caption": "x"}), 422)
    assert_error(media(client, conversation_id, caption="x" * 1025), 422)


def test_a_storage_failure_marks_the_message_failed_and_sends_nothing(client, session_factory, whatsapp, storage):
    conversation_id = open_conversation(client, session_factory)
    storage.fail_uploads = True
    assert_error(media(client, conversation_id), 502)
    assert history(client, conversation_id)[-1]["delivery_status"] == "failed"
    assert whatsapp.uploads == [] and whatsapp.sent == []


def test_a_meta_upload_failure_marks_the_message_failed(client, session_factory, whatsapp, storage):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.media_error = WhatsAppApiError("subida rechazada", status=400, code=131053)
    assert_error(media(client, conversation_id), 502)
    last = history(client, conversation_id)[-1]
    assert last["delivery_status"] == "failed" and last["media"]["is_stored"] is True  # el archivo quedó guardado
    assert whatsapp.sent == []


def test_a_meta_send_failure_after_upload_marks_the_message_failed(client, session_factory, whatsapp):
    conversation_id = open_conversation(client, session_factory)
    whatsapp.send_error = WhatsAppApiError("rechazado", status=400, code=131009)
    assert_error(media(client, conversation_id), 502)
    assert history(client, conversation_id)[-1]["delivery_status"] == "failed"


def test_media_for_a_missing_conversation(client):
    assert_error(media(client, 999), 404)


# --- permisos ----------------------------------------------------------------------------------------------------------------------


def test_sending_requires_the_send_permission(anon_client, session_factory):
    from tests.integration.auth_helpers import bearer, make_user, token_for

    user = make_user(session_factory, ["message.read", "conversation.read"])
    headers = bearer(token_for(anon_client, user["email"], user["password"]))
    base = f"{CONVERSATIONS}/1/messages"
    assert_error(anon_client.post(base, json={"content": "x"}, headers=headers), 403)
    assert_error(anon_client.post(base + "/template", json={"template_name": "a", "language_code": "es"}, headers=headers), 403)
    assert_error(anon_client.post(base + "/media", files={"file": ("a.jpg", JPEG, "image/jpeg")}, headers=headers), 403)
    assert_error(anon_client.post(base, json={"content": "x"}), 401)
