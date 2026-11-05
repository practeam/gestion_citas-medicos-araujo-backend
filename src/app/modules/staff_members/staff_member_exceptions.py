from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class StaffMemberNotFoundError(NotFoundError):
    default_message = "No se encontró el miembro del personal solicitado"


class StaffMemberPersonNotFoundError(UnprocessableEntityError):
    default_message = "La persona indicada no existe"


class StaffMemberPersonInactiveError(ConflictError):
    default_message = "La persona indicada está inactiva"


class StaffMemberAlreadyExistsError(ConflictError):
    default_message = "La persona ya tiene un registro de miembro del personal"


class EmployeeNumberAlreadyExistsError(ConflictError):
    default_message = "Ya existe un miembro del personal con ese número de empleado"


class StaffMemberNotAvailableError(ConflictError):
    default_message = (
        "El miembro del personal no puede recibir nuevas citas ni asignaciones "
        "(inactivo, terminado o de licencia)"
    )


class StaffMemberCredentialsRequiredError(UnprocessableEntityError):
    default_message = "El personal debe tener correo electrónico y contraseña"


class StaffMemberEmailAlreadyExistsError(ConflictError):
    default_message = "Ya existe un miembro del personal con ese correo electrónico"
