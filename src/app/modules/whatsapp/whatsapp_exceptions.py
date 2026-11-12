from app.core.exceptions import AppError, ConflictError, NotFoundError, UnprocessableEntityError


class WhatsAppNotConfiguredError(AppError):
    status_code = 503
    default_message = "La integración con WhatsApp no está configurada"


class WebhookVerificationError(AppError):
    status_code = 403
    default_message = "No se pudo verificar el webhook"


class WebhookSignatureError(AppError):
    status_code = 403
    default_message = "La firma de la solicitud no es válida"


class WebhookProcessingError(AppError):
    """Algún evento del lote falló: se responde 500 para que Meta reintente (el procesamiento es idempotente)."""

    status_code = 500
    default_message = "No se pudo procesar el evento"


class WhatsAppApiError(AppError):
    """Error devuelto por la Graph API o fallo de comunicación con ella (nunca incluye credenciales)."""

    status_code = 502
    default_message = "WhatsApp no pudo procesar la solicitud"

    def __init__(
        self,
        message: str | None = None,
        status: int | None = None,
        code: int | None = None,
        outcome_unknown: bool = False,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        # `True` si la solicitud pudo haber llegado a Meta (tiempo de espera o 5xx en un envío no idempotente):
        # no se sabe si el mensaje salió y no debe reintentarse a ciegas.
        self.outcome_unknown = outcome_unknown


class ReplyWindowClosedError(ConflictError):
    default_message = (
        "Pasaron más de 24 horas desde el último mensaje del contacto: solo se pueden enviar plantillas aprobadas"
    )


class MediaValidationError(UnprocessableEntityError):
    default_message = "El archivo no es válido"


class MediaUnavailableError(ConflictError):
    default_message = "El archivo no está disponible: no se pudo recuperar de WhatsApp"


class MediaNotFoundError(NotFoundError):
    default_message = "El mensaje no tiene un archivo adjunto"
