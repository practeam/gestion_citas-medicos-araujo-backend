from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class RolePermissionPermissionNotFoundError(UnprocessableEntityError):
    default_message = "El permiso indicado no existe"


class RolePermissionRoleInactiveError(ConflictError):
    default_message = "No se pueden asignar permisos a un rol inactivo; active el rol primero"


class RolePermissionPermissionInactiveError(ConflictError):
    default_message = "No se puede asignar un permiso inactivo"


class RolePermissionAlreadyAssignedError(ConflictError):
    default_message = "El permiso ya está asignado a este rol"


class RolePermissionNotFoundError(NotFoundError):
    default_message = "El rol no tiene asignado ese permiso"
