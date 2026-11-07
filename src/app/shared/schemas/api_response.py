from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")

ERROR_DESCRIPTIONS = {
    400: "Solicitud incorrecta",
    401: "No autenticado: falta el token o no es válido",
    403: "El usuario autenticado no tiene el permiso requerido",
    404: "Recurso no encontrado",
    409: "Conflicto con el estado actual del recurso",
    422: "Los datos enviados no son válidos",
    500: "Error interno",
    502: "Error al comunicarse con un proveedor externo (WhatsApp o almacenamiento)",
    503: "La integración externa requerida no está configurada",
}


class ApiData(BaseModel, Generic[T]):
    result: T | None
    details: dict[str, object] | None = None


class ApiResponse(BaseModel, Generic[T]):
    error: bool
    message: str
    data: ApiData[T]
    code: int


def success_response(result: T, message: str, code: int = 200) -> ApiResponse[T]:
    return ApiResponse(error=False, message=message, data=ApiData(result=result), code=code)


def error_response(
    code: int, message: str, details: dict[str, object] | None = None
) -> ApiResponse[None]:
    return ApiResponse(
        error=True, message=message, data=ApiData(result=None, details=details), code=code
    )


def error_responses(*codes: int) -> dict[int | str, dict[str, object]]:
    """Declara en OpenAPI las respuestas de error que usan el envoltorio común."""
    return {
        code: {"model": ApiResponse[None], "description": ERROR_DESCRIPTIONS[code]}
        for code in codes
    }
