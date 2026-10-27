import json
import logging

from app.main import app

BOOM_PATH = "/_test/boom"


def test_unknown_route_uses_error_envelope(client):
    response = client.get("/api/v1/nope")
    body = response.json()
    assert response.status_code == 404
    assert body == {
        "error": True,
        "message": "Recurso no encontrado",
        "data": {"result": None, "details": None},
        "code": 404,
    }


def test_method_not_allowed_uses_error_envelope(client):
    response = client.delete("/api/v1/roles")
    assert response.status_code == 405
    assert response.json()["code"] == 405


def test_validation_error_does_not_echo_input(client):
    response = client.post("/api/v1/roles", json={"name": 123, "extra": "secreto"})
    assert response.status_code == 422
    assert "secreto" not in response.text
    error = response.json()["data"]["details"]["errors"][0]
    assert set(error) == {"loc", "message", "type"}


def test_request_id_is_generated_and_returned(client):
    response = client.get("/api/v1/roles")
    assert len(response.headers["X-Request-ID"]) == 32


def test_valid_client_request_id_is_preserved(client):
    response = client.get("/api/v1/roles", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"


def test_invalid_client_request_id_is_replaced(client):
    response = client.get("/api/v1/roles", headers={"X-Request-ID": "bad id with spaces"})
    assert response.headers["X-Request-ID"] != "bad id with spaces"
    assert len(response.headers["X-Request-ID"]) == 32


def test_unexpected_error_is_safe_and_traceable(client, caplog):
    @app.get(BOOM_PATH)
    def boom():
        raise RuntimeError("detalle interno: SELECT * FROM role")

    try:
        with caplog.at_level(logging.INFO):
            response = client.get(BOOM_PATH, headers={"X-Request-ID": "trace-1"})
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") != BOOM_PATH]

    body = response.json()
    assert response.status_code == 500
    assert body["code"] == 500 and body["error"] is True
    assert "SELECT" not in response.text and "Traceback" not in response.text
    assert response.headers["X-Request-ID"] == "trace-1"
    # El traceback se registra una sola vez (en el manejador global).
    assert sum(1 for r in caplog.records if r.exc_info) == 1


def test_request_completed_log_has_status_and_duration(client, caplog):
    with caplog.at_level(logging.INFO, logger="app.api.middleware.request_logging_middleware"):
        client.get("/api/v1/roles")
    record = next(r for r in caplog.records if getattr(r, "event", "") == "http.request_completed")
    assert record.http_status == 200
    assert record.http_method == "GET"
    assert record.http_route == "/api/v1/roles"
    assert record.duration_ms >= 0


def test_log_route_uses_template_not_concrete_values(client, caplog):
    with caplog.at_level(logging.INFO, logger="app.api.middleware.request_logging_middleware"):
        client.get("/api/v1/roles/4242")
        client.get("/api/v1/does-not-exist")
    routes = [r.http_route for r in caplog.records if getattr(r, "event", "") == "http.request_completed"]
    assert routes == ["/api/v1/roles/{role_id}", None]


def test_json_formatter_includes_request_id_and_redacts(client):
    from app.core.logging.logging_config import JsonFormatter

    record = logging.LogRecord("x", logging.INFO, __file__, 1, "msg", (), None)
    record.password = "hunter2"
    record.request_id = "rid-9"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["request_id"] == "rid-9"
    assert payload["password"] == "[REDACTED]"
    assert "hunter2" not in json.dumps(payload)
