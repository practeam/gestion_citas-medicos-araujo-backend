from app.core.exceptions import ConflictError, NotFoundError


class RoleNotFoundError(NotFoundError):
    default_message = "No se encontró el rol solicitado"


class RoleNameAlreadyExistsError(ConflictError):
    default_message = "Ya existe un rol con ese nombre"
