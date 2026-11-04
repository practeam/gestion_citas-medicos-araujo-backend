class AppError(Exception):
    """Error funcional esperado; los manejadores globales lo convierten en una respuesta HTTP."""

    status_code = 400
    default_message = "La operación no se pudo completar"
    headers: dict[str, str] | None = None  # cabeceras HTTP de la respuesta (p. ej. WWW-Authenticate)

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    default_message = "Recurso no encontrado"


class ConflictError(AppError):
    status_code = 409
    default_message = "La operación entra en conflicto con el estado actual del recurso"


class UnprocessableEntityError(AppError):
    """La solicitud es válida estructuralmente pero incumple una regla de dominio."""

    status_code = 422
    default_message = "No se puede procesar la solicitud"
