from app.core.exceptions import ConflictError, NotFoundError


class ClinicNotFoundError(NotFoundError):
    default_message = "No se encontró la clínica solicitada"


class ClinicNameAlreadyExistsError(ConflictError):
    default_message = "Ya existe una clínica con ese nombre"
