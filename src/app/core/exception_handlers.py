import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError
from app.shared.schemas.api_response import error_response

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"

_HTTP_MESSAGES = {
    404: "Recurso no encontrado",
    405: "Método no permitido",
}


def _json(code: int, message: str, details: dict[str, object] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=code,
        content=error_response(code, message, details).model_dump(mode="json"),
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    response = _json(exc.status_code, exc.message)
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {"loc": list(error["loc"]), "message": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return _json(422, "Los datos enviados no son válidos", {"errors": errors})


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = _HTTP_MESSAGES.get(exc.status_code, str(exc.detail))
    response = _json(exc.status_code, message)
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    logger.error(
        "Unexpected error",
        exc_info=exc,
        extra={"event": "http.unexpected_error", "request_id": request_id},
    )
    response = _json(500, "Ocurrió un error interno. Intente nuevamente más tarde")
    if request_id:
        # Esta respuesta la emite ServerErrorMiddleware, fuera del middleware de trazabilidad.
        response.headers[REQUEST_ID_HEADER] = request_id
    return response


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
