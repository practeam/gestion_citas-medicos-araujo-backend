from app.core.exceptions import ConflictError, NotFoundError


class PermissionNotFoundError(NotFoundError):
    default_message = "No se encontró el permiso solicitado"


class PermissionNameAlreadyExistsError(ConflictError):
    default_message = "Ya existe un permiso con ese nombre"
