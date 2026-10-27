from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class AppointmentDetailNotFoundError(NotFoundError):
    default_message = "No se encontró el detalle solicitado"


class DetailProcedureNotFoundError(UnprocessableEntityError):
    default_message = "El procedimiento indicado no existe"


class DetailProcedureInactiveError(ConflictError):
    default_message = "No se puede agregar un procedimiento inactivo"


class DetailPriceNotAllowedError(UnprocessableEntityError):
    default_message = "El precio unitario debe coincidir con el precio base del procedimiento"


class AppointmentDetailsLockedError(ConflictError):
    default_message = "No se pueden modificar los detalles de una cita completada o cancelada"
