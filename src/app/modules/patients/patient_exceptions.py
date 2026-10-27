from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class PatientNotFoundError(NotFoundError):
    default_message = "No se encontró el paciente solicitado"


class PatientPersonNotFoundError(UnprocessableEntityError):
    default_message = "La persona indicada no existe"


class PatientPersonInactiveError(ConflictError):
    default_message = "La persona indicada está inactiva"


class PatientAlreadyExistsError(ConflictError):
    default_message = "La persona ya tiene un registro de paciente"


class PatientNumberAlreadyExistsError(ConflictError):
    default_message = "Ya existe un paciente con ese número de paciente"
