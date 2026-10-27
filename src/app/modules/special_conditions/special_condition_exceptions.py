from app.core.exceptions import ConflictError, NotFoundError


class SpecialConditionNotFoundError(NotFoundError):
    default_message = "No se encontró la condición especial solicitada"


class SpecialConditionNameAlreadyExistsError(ConflictError):
    default_message = "Ya existe una condición especial con ese nombre"
