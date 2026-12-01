from datetime import timedelta
from typing import Literal

# Canales habilitados en la aplicación (spec 19); el campo admite canales futuros.
Channel = Literal["whatsapp"]
ENABLED_CHANNELS = ("whatsapp",)

# Responsable de la conversación (spec 29): un solo responsable a la vez.
Handler = Literal["ai", "staff"]
HANDLER_AI = "ai"
HANDLER_STAFF = "staff"
HANDLERS = (HANDLER_AI, HANDLER_STAFF)

# Motivos de derivación a personal (spec 29 §6.4): lista cerrada.
HANDOFF_USER_REQUESTED_HUMAN = "user_requested_human"
HANDOFF_UNSUPPORTED_MEDIA = "unsupported_media"
HANDOFF_OUT_OF_SCOPE = "out_of_scope"
HANDOFF_MEDICAL_ADVICE = "medical_advice"
HANDOFF_COMPLAINT = "complaint"
HANDOFF_IDENTITY_UNVERIFIED = "identity_unverified"
HANDOFF_AGENT_ERROR = "agent_error"
HANDOFF_REPEATED_FAILURE = "repeated_failure"
HANDOFF_OTHER = "other"
HANDOFF_REASONS = (
    HANDOFF_USER_REQUESTED_HUMAN,
    HANDOFF_UNSUPPORTED_MEDIA,
    HANDOFF_OUT_OF_SCOPE,
    HANDOFF_MEDICAL_ADVICE,
    HANDOFF_COMPLAINT,
    HANDOFF_IDENTITY_UNVERIFIED,
    HANDOFF_AGENT_ERROR,
    HANDOFF_REPEATED_FAILURE,
    HANDOFF_OTHER,
)

ConversationStatus = Literal["open", "closed"]
STATUS_OPEN = "open"
STATUS_CLOSED = "closed"

# Mensajes (specs 20 y 25).
DIRECTION_INBOUND = "inbound"
DIRECTION_OUTBOUND = "outbound"
SENDER_PERSON = "person"
SENDER_AI = "ai"
SENDER_STAFF = "staff"
MESSAGE_TYPE_TEXT = "text"
MESSAGE_TYPE_IMAGE = "image"
MESSAGE_TYPE_AUDIO = "audio"
MESSAGE_TYPE_DOCUMENT = "document"
MESSAGE_TYPE_TEMPLATE = "template"
# Tipo entrante que el sistema aún no procesa (video, ubicación, sticker...): se guarda como marcador
# para que el personal vea que el contacto escribió, sin perder el mensaje.
MESSAGE_TYPE_UNSUPPORTED = "unsupported"
MEDIA_MESSAGE_TYPES = (MESSAGE_TYPE_IMAGE, MESSAGE_TYPE_AUDIO, MESSAGE_TYPE_DOCUMENT)
MessageType = Literal["text", "image", "audio", "document", "template", "unsupported"]

DELIVERY_RECEIVED = "received"
DELIVERY_QUEUED = "queued"
DELIVERY_SENT = "sent"
DELIVERY_DELIVERED = "delivered"
DELIVERY_READ = "read"
DELIVERY_FAILED = "failed"

# Orden de avance de un mensaje saliente; `failed` solo es posible desde `queued` o `sent`.
DELIVERY_RANK = {DELIVERY_QUEUED: 0, DELIVERY_SENT: 1, DELIVERY_DELIVERED: 2, DELIVERY_READ: 3}

# Límite razonable de texto (la spec no lo fija; coincide con el de WhatsApp).
MAX_MESSAGE_LENGTH = 4096

# Ventana de atención de WhatsApp: fuera de ella solo se pueden enviar plantillas aprobadas.
SERVICE_WINDOW = timedelta(hours=24)
# Historial y bandeja muestran por defecto la actividad de las últimas 24 horas; el cliente retrocede con el cursor.
RECENT_WINDOW = timedelta(hours=24)
