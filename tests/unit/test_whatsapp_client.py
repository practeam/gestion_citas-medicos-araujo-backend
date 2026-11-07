"""Cliente de la Graph API contra un transporte HTTP simulado: payloads, reintentos y errores."""

import json

import httpx
import pytest

from app.core.config import Settings
from app.modules.whatsapp.clients.whatsapp_client import Recipient, WhatsAppClient
from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError, WhatsAppNotConfiguredError

TOKEN = "token-super-secreto"


def settings(**overrides) -> Settings:
    values = {"whatsapp_access_token": TOKEN, "whatsapp_phone_number_id": "PN1", "whatsapp_api_version": "v27.0"}
    values.update(overrides)
    return Settings(**values)


def make_client(handler, **overrides) -> tuple[WhatsAppClient, list[httpx.Request], list[float]]:
    requests: list[httpx.Request] = []
    pauses: list[float] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request, len(requests))

    http = httpx.Client(transport=httpx.MockTransport(record))
    return WhatsAppClient(settings(**overrides), http=http, sleep=pauses.append), requests, pauses


def ok_message(_request, _n):
    return httpx.Response(200, json={"messages": [{"id": "wamid.ABC"}]})


def body_of(request: httpx.Request) -> dict:
    return json.loads(request.content)


def test_text_message_payload_and_url_use_the_configured_version_and_number():
    client, requests, _ = make_client(ok_message)
    assert client.send_text(Recipient(wa_id="51987654321"), "Hola") == "wamid.ABC"
    request = requests[0]
    assert str(request.url) == "https://graph.facebook.com/v27.0/PN1/messages"
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert body_of(request) == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "51987654321",
        "type": "text",
        "text": {"preview_url": False, "body": "Hola"},
    }


def test_a_bsuid_recipient_uses_the_recipient_field_and_omits_to():
    client, requests, _ = make_client(ok_message)
    client.send_text(Recipient(bsuid="PE.123"), "Hola")
    payload = body_of(requests[0])
    assert payload["recipient"] == "PE.123" and "to" not in payload


def test_media_payload_by_media_id_with_caption_and_filename_only_where_supported():
    client, requests, _ = make_client(ok_message)
    to = Recipient(wa_id="51987654321")
    client.send_media(to, "document", "M1", "Resultados", "informe.pdf")
    client.send_media(to, "image", "M2", "Foto", "ignorado.jpg")
    client.send_media(to, "audio", "M3", "no aplica", "ignorado.ogg")
    document, image, audio = (body_of(r) for r in requests)
    assert document["document"] == {"id": "M1", "caption": "Resultados", "filename": "informe.pdf"}
    assert image["image"] == {"id": "M2", "caption": "Foto"}
    assert audio["audio"] == {"id": "M3"}


def test_template_payload_includes_language_and_components():
    client, requests, _ = make_client(ok_message)
    components = [{"type": "body", "parameters": [{"type": "text", "text": "Ana"}]}]
    client.send_template(Recipient(wa_id="519"), "recordatorio_cita", "es_PE", components)
    assert body_of(requests[0])["template"] == {
        "name": "recordatorio_cita",
        "language": {"code": "es_PE"},
        "components": components,
    }
    client.send_template(Recipient(wa_id="519"), "hola", "es", None)
    assert "components" not in body_of(requests[1])["template"]


def test_unconfigured_client_refuses_to_call_meta():
    client, requests, _ = make_client(ok_message, whatsapp_access_token="")
    with pytest.raises(WhatsAppNotConfiguredError):
        client.send_text(Recipient(wa_id="519"), "Hola")
    assert requests == []


def test_a_meta_error_becomes_a_provider_error_without_leaking_provider_text_or_token(caplog):
    def reject(_request, _n):
        error = {"message": "Recipient 51987654321 not allowed", "code": 131030, "fbtrace_id": "TRACE1"}
        return httpx.Response(400, json={"error": error})

    client, requests, _ = make_client(reject)
    with caplog.at_level("DEBUG"), pytest.raises(WhatsAppApiError) as error:
        client.send_text(Recipient(wa_id="51987654321"), "Hola")
    assert (error.value.status, error.value.code) == (400, 131030)
    assert "51987654321" not in error.value.message and TOKEN not in error.value.message
    assert len(requests) == 1  # un 4xx no se reintenta
    assert TOKEN not in caplog.text and "51987654321" not in caplog.text


def test_send_is_retried_when_the_request_never_reached_meta():
    def flaky(request, n):
        if n < 3:
            raise httpx.ConnectError("sin conexión", request=request)
        return ok_message(request, n)

    client, requests, pauses = make_client(flaky)
    assert client.send_text(Recipient(wa_id="519"), "Hola") == "wamid.ABC"
    assert len(requests) == 3 and len(pauses) == 2


def test_send_is_retried_on_rate_limit_but_not_on_server_errors():
    def limited(request, n):
        return httpx.Response(429, json={"error": {"code": 130429}}) if n == 1 else ok_message(request, n)

    client, requests, _ = make_client(limited)
    client.send_text(Recipient(wa_id="519"), "Hola")
    assert len(requests) == 2

    client, requests, _ = make_client(lambda r, n: httpx.Response(500, json={"error": {"code": 1}}))
    with pytest.raises(WhatsAppApiError):
        client.send_text(Recipient(wa_id="519"), "Hola")
    assert len(requests) == 1  # un 5xx puede haberse procesado: reintentar podría duplicar el mensaje


def test_send_is_not_retried_after_a_read_timeout():
    def slow(request, n):
        raise httpx.ReadTimeout("lento", request=request)

    client, requests, _ = make_client(slow)
    with pytest.raises(WhatsAppApiError):
        client.send_text(Recipient(wa_id="519"), "Hola")
    assert len(requests) == 1


def test_retries_are_bounded():
    def down(request, n):
        raise httpx.ConnectError("sin conexión", request=request)

    client, requests, _ = make_client(down)
    with pytest.raises(WhatsAppApiError):
        client.send_text(Recipient(wa_id="519"), "Hola")
    assert len(requests) == 3


def test_unexpected_send_response_is_an_error():
    client, _, _ = make_client(lambda r, n: httpx.Response(200, json={"foo": "bar"}))
    with pytest.raises(WhatsAppApiError):
        client.send_text(Recipient(wa_id="519"), "Hola")


def test_upload_media_posts_multipart_and_returns_the_media_id():
    client, requests, _ = make_client(lambda r, n: httpx.Response(200, json={"id": "MEDIA1"}))
    assert client.upload_media(b"%PDF-1.4", "application/pdf", "a.pdf") == "MEDIA1"
    request = requests[0]
    assert str(request.url) == "https://graph.facebook.com/v27.0/PN1/media"
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert b'name="messaging_product"' in request.content and b"whatsapp" in request.content
    assert b'name="type"' in request.content and b"application/pdf" in request.content


def test_upload_is_retried_on_server_errors_because_it_is_idempotent():
    client, requests, _ = make_client(
        lambda r, n: httpx.Response(503) if n == 1 else httpx.Response(200, json={"id": "M"})
    )
    assert client.upload_media(b"x", "text/plain", "a.txt") == "M" and len(requests) == 2


def test_get_media_returns_descriptor_and_rejects_insecure_urls():
    data = {"url": "https://lookaside.fbsbx.com/x", "mime_type": "image/jpeg", "file_size": 123, "id": "M1"}
    client, requests, _ = make_client(lambda r, n: httpx.Response(200, json=data))
    descriptor = client.get_media("M1")
    assert (descriptor.url, descriptor.mime_type, descriptor.file_size) == (data["url"], "image/jpeg", 123)
    assert str(requests[0].url) == "https://graph.facebook.com/v27.0/M1"

    insecure = dict(data, url="http://lookaside.fbsbx.com/x")
    client, _, _ = make_client(lambda r, n: httpx.Response(200, json=insecure))
    with pytest.raises(WhatsAppApiError):
        client.get_media("M1")


def test_download_sends_the_token_and_returns_the_bytes():
    client, requests, _ = make_client(lambda r, n: httpx.Response(200, content=b"binario"))
    assert client.download_media("https://lookaside.fbsbx.com/x", 100) == b"binario"
    assert requests[0].headers["Authorization"] == f"Bearer {TOKEN}"


def test_download_aborts_when_the_size_limit_is_exceeded():
    client, _, _ = make_client(lambda r, n: httpx.Response(200, content=b"x" * 1000))
    with pytest.raises(WhatsAppApiError):
        client.download_media("https://lookaside.fbsbx.com/x", 999)


def test_download_retries_server_errors_and_fails_fast_on_client_errors():
    client, requests, _ = make_client(lambda r, n: httpx.Response(502) if n < 3 else httpx.Response(200, content=b"ok"))
    assert client.download_media("https://x.example/f", 10) == b"ok" and len(requests) == 3

    client, requests, _ = make_client(lambda r, n: httpx.Response(404))
    with pytest.raises(WhatsAppApiError) as error:
        client.download_media("https://x.example/f", 10)
    assert error.value.status == 404 and len(requests) == 1
