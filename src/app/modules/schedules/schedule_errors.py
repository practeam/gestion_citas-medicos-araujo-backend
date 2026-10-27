from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class ScheduleNotFoundError(NotFoundError):
    default_message = "No se encontró el horario solicitado"


class ScheduleOverlapError(ConflictError):
    default_message = "El horario se solapa con otro horario activo del mismo recurso"


class InvalidScheduleError(UnprocessableEntityError):
    default_message = "El horario no es válido"


class ScheduleTargetNotFoundError(UnprocessableEntityError):
    default_message = "La clínica o el miembro del personal indicado no existe"


class ScheduleExceptionNotFoundError(NotFoundError):
    default_message = "No se encontró la excepción de horario solicitada"


class ScheduleOverrideNotFoundError(NotFoundError):
    default_message = "No se encontró la modificación de horario solicitada"


class ScheduleOverrideOverlapError(ConflictError):
    default_message = "El intervalo se solapa con otra modificación activa del mismo objetivo"
