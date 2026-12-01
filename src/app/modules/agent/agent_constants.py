"""Constantes del agente conversacional (spec 29)."""

from datetime import timedelta

# Estados del trabajo de la cola (la cola es la propia tabla `agent_job`).
STATUS_QUEUED = "queued"
STATUS_PROCESSING = "processing"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"
STATUSES = (STATUS_QUEUED, STATUS_PROCESSING, STATUS_COMPLETED, STATUS_FAILED, STATUS_SKIPPED)
ACTIVE_STATUSES = (STATUS_QUEUED, STATUS_PROCESSING)

# Identificación del paciente en la conversación (spec 30 §5.1).
IDENTITY_UNIDENTIFIED = "unidentified"
IDENTITY_PENDING = "pending_verification"
IDENTITY_VERIFIED = "verified"
IDENTITY_STATUSES = (IDENTITY_UNIDENTIFIED, IDENTITY_PENDING, IDENTITY_VERIFIED)

# Reintentos con espera exponencial tras un fallo del modelo o de la red.
RETRY_BASE_SECONDS = 15
BATCH_SIZE = 10
ORPHAN_SCAN_EVERY = timedelta(seconds=30)

# Textos fijos: los usa el código, nunca el modelo.
TEXT_UNSUPPORTED_MEDIA = (
    "Por ahora solo puedo leer mensajes de texto. Una persona del equipo revisará tu archivo."
)
TEXT_HANDOFF_DEFAULT = "Te comunico con una persona del equipo, te responderá en breve."
TEXT_AGENT_ERROR = (
    "Disculpa, tuve un inconveniente para responderte. Una persona del equipo te atenderá en breve."
)
TEXT_RATE_LIMIT = (
    "Para ayudarte mejor, una persona del equipo continuará con tu consulta. Te responderá en breve."
)

MAX_REPLY_LENGTH = 4000  # por debajo del máximo de WhatsApp (4096)
