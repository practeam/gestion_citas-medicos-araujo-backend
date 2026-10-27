from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class PersonNotFoundError(NotFoundError):
    default_message = "No se encontró la persona solicitada"


class PersonDocumentAlreadyExistsError(ConflictError):
    default_message = "Ya existe una persona con ese tipo y número de documento"


class PersonDocumentIncompleteError(UnprocessableEntityError):
    default_message = "document_type y document_number deben indicarse juntos o omitirse juntos"
