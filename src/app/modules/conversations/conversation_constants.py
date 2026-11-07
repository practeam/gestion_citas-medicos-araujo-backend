from datetime import timedelta
from typing import Literal

# Canales habilitados en la aplicación (spec 19); el campo admite canales futuros.
Channel = Literal["whatsapp"]
ENABLED_CHANNELS = ("whatsapp",)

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
