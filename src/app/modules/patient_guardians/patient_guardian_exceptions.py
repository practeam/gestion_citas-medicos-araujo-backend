from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class PatientGuardianNotFoundError(NotFoundError):
    default_message = "No se encontró el apoderado indicado para ese paciente"


class GuardianPersonNotFoundError(UnprocessableEntityError):
    default_message = "La persona indicada no existe"


class GuardianPatientInactiveError(ConflictError):
    default_message = "El paciente está inactivo"


class GuardianPersonInactiveError(ConflictError):
    default_message = "La persona indicada está inactiva"


class GuardianAlreadyAssignedError(ConflictError):
    default_message = "La persona ya es apoderada de ese paciente"
