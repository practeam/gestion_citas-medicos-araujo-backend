from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class AppointmentNotFoundError(NotFoundError):
    default_message = "No se encontró la cita solicitada"


class AppointmentPatientNotFoundError(UnprocessableEntityError):
    default_message = "El paciente indicado no existe"


class AppointmentStaffNotFoundError(UnprocessableEntityError):
    default_message = "El miembro del personal indicado no existe"


class AppointmentPatientNotAllowedError(ConflictError):
    default_message = "El paciente o su persona están inactivos"


class AppointmentOutsideAvailabilityError(ConflictError):
    default_message = "El intervalo está fuera de la disponibilidad del miembro del personal"


class AppointmentOverlapError(ConflictError):
    default_message = "El miembro del personal ya tiene una cita en ese intervalo"


class AppointmentInvalidTransitionError(ConflictError):
    default_message = "La transición de estado solicitada no está permitida"


class AppointmentNotEditableError(ConflictError):
    default_message = "Las citas completadas o canceladas no se pueden modificar"


class AppointmentInvalidIntervalError(UnprocessableEntityError):
    default_message = "ends_at debe ser posterior a starts_at"


class AppointmentDetailsExceedDurationError(ConflictError):
    default_message = "La duración de la cita es menor que la suma de la duración de sus detalles"
