from app.core.exceptions import ConflictError, NotFoundError


class PatientSpecialConditionNotFoundError(NotFoundError):
    default_message = "El paciente no tiene asignada esa condición especial"


class SpecialConditionInactiveError(ConflictError):
    default_message = "No se puede asignar una condición especial inactiva"
