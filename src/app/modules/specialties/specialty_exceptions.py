from app.core.exceptions import ConflictError, NotFoundError


class SpecialtyNotFoundError(NotFoundError):
    default_message = "No se encontró la especialidad solicitada"


class SpecialtyNameAlreadyExistsError(ConflictError):
    default_message = "Ya existe una especialidad con ese nombre"
