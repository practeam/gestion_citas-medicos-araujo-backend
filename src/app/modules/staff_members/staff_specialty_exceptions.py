from app.core.exceptions import ConflictError, NotFoundError


class StaffSpecialtyNotFoundError(NotFoundError):
    default_message = "El miembro del personal no tiene asignada esa especialidad"


class SpecialtyInactiveError(ConflictError):
    default_message = "No se puede asignar una especialidad inactiva"
