import logging
import re
import uuid
from time import perf_counter

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging.log_context import reset_request_id, set_request_id

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _resolve_request_id(scope: Scope) -> str:
    for name, value in scope["headers"]:
        if name.decode("latin-1").lower() == REQUEST_ID_HEADER.lower():
            candidate = value.decode("latin-1")
            if _VALID_REQUEST_ID.match(candidate):
                return candidate
            break
    return uuid.uuid4().hex


def _route_template(scope: Scope) -> str | None:
    """Ruta con los parámetros como `{nombre}`; None si ninguna ruta coincidió."""
    if scope.get("route") is None:
        return None
    names = {str(value): name for name, value in scope.get("path_params", {}).items()}
    return "/".join(
        "{%s}" % names[segment] if segment in names else segment
        for segment in scope["path"].split("/")
    )


class RequestLoggingMiddleware:
    """Asigna `request_id`, lo devuelve en `X-Request-ID` y registra resultado y duración."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _resolve_request_id(scope)
        scope.setdefault("state", {})["request_id"] = request_id
        token = set_request_id(request_id)
        started = perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            logger.log(
                logging.ERROR if status_code >= 500 else logging.INFO,
                "Request completed",
                extra={
                    "event": "http.request_completed",
                    "http_method": scope["method"],
                    "http_route": _route_template(scope),
                    "http_status": status_code,
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                },
            )
            reset_request_id(token)
