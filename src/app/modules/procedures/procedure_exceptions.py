from app.core.exceptions import NotFoundError


class ProcedureNotFoundError(NotFoundError):
    default_message = "No se encontró el procedimiento solicitado"
