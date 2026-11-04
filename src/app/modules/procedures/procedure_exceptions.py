from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class ProcedureNotFoundError(NotFoundError):
    default_message = "No se encontró el procedimiento solicitado"


class ProcedureNameAlreadyExistsError(ConflictError):
    default_message = "Ya existe un procedimiento con ese nombre"


class ProcedureCodeAlreadyExistsError(ConflictError):
    default_message = "Ya existe un procedimiento con ese código"


class ParentProcedureNotFoundError(UnprocessableEntityError):
    default_message = "El procedimiento padre indicado no existe"


class ParentProcedureInactiveError(ConflictError):
    default_message = "El procedimiento padre está desactivado"


class ProcedureSelfParentError(UnprocessableEntityError):
    default_message = "Un procedimiento no puede ser su propio padre"


class ProcedureCircularHierarchyError(ConflictError):
    default_message = "La jerarquía de procedimientos no puede ser circular"


class InvalidPriceRangeError(UnprocessableEntityError):
    default_message = "min_price no puede ser mayor que max_price"
