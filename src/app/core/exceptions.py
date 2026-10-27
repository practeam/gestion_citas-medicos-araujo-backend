class AppError(Exception):
    """Error funcional esperado; los manejadores globales lo convierten en una respuesta HTTP."""

    status_code = 400
    default_message = "La operación no se pudo completar"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    default_message = "Recurso no encontrado"


class ConflictError(AppError):
    status_code = 409
    default_message = "La operación entra en conflicto con el estado actual del recurso"
