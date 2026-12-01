from app.core.exceptions import ConflictError, NotFoundError, UnprocessableEntityError


class ConversationNotFoundError(NotFoundError):
    default_message = "No se encontró la conversación solicitada"


class ConversationPersonNotFoundError(UnprocessableEntityError):
    default_message = "La persona indicada no existe"


class ConversationClosedError(ConflictError):
    default_message = "No se puede cambiar el responsable de una conversación cerrada"


class MessageNotFoundError(NotFoundError):
    default_message = "No se encontró el mensaje solicitado"


class MessageDeliveryNotApplicableError(ConflictError):
    default_message = "El estado de entrega de un mensaje entrante no se puede modificar"


class AssignmentNotFoundError(NotFoundError):
    default_message = "No se encontró la asignación solicitada"


class AssignmentStaffNotFoundError(UnprocessableEntityError):
    default_message = "El miembro del personal indicado no existe"


class AssignmentConversationClosedError(ConflictError):
    default_message = "No se puede asignar una conversación cerrada"


class AssignmentAlreadyEndedError(ConflictError):
    default_message = "La asignación ya está terminada"


class AssignmentConcurrencyError(ConflictError):
    default_message = "La conversación acaba de ser asignada por otra solicitud; reintente"


class ConversationContactRequiredError(UnprocessableEntityError):
    default_message = "No se puede identificar al contacto de la conversación (sin identificador del canal ni teléfono)"


class ConversationAlreadyOpenError(ConflictError):
    default_message = "Ya existe una conversación abierta con este contacto en el canal"
