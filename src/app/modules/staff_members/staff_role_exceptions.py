from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class StaffRoleRoleNotFoundError(UnprocessableEntityError):
    default_message = "El rol indicado no existe"


class StaffRoleRoleInactiveError(ConflictError):
    default_message = "No se puede asignar un rol inactivo"


class StaffRoleAlreadyAssignedError(ConflictError):
    default_message = "El rol ya está asignado a este miembro del personal"


class StaffRoleNotFoundError(NotFoundError):
    default_message = "El miembro del personal no tiene asignado ese rol"
