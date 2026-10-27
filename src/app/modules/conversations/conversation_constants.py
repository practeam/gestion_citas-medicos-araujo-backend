from typing import Literal

# Canales habilitados en la aplicación (spec 19); el campo admite canales futuros.
Channel = Literal["whatsapp"]
ENABLED_CHANNELS = ("whatsapp",)

ConversationStatus = Literal["open", "closed"]
STATUS_OPEN = "open"
STATUS_CLOSED = "closed"

# Mensajes (spec 20). `message_type` solo admite texto hasta que exista soporte multimedia.
DIRECTION_INBOUND = "inbound"
DIRECTION_OUTBOUND = "outbound"
SENDER_PERSON = "person"
SENDER_AI = "ai"
SENDER_STAFF = "staff"
MESSAGE_TYPE_TEXT = "text"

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
