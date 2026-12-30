from datetime import timedelta

# Tipo y canal del recordatorio. `appointment_id + reminder_type` es único (idempotencia).
REMINDER_TYPE_WHATSAPP_24H = "whatsapp_24h"
CHANNEL_WHATSAPP = "whatsapp"

# Estados del recordatorio (la cola es la propia tabla: `queued` = trabajo pendiente de procesar).
STATUS_QUEUED = "queued"
STATUS_PROCESSING = "processing"
STATUS_SENT = "sent"  # Meta aceptó la solicitud de envío (no implica entrega)
STATUS_DELIVERED = "delivered"  # confirmación de entrega recibida por webhook
STATUS_FAILED = "failed"
STATUS_UNCERTAIN = "uncertain"  # no se sabe si el mensaje salió: nunca se reintenta a ciegas
STATUS_SKIPPED = "skipped"  # el worker comprobó que ya no procede enviarlo
STATUSES = (
    STATUS_QUEUED,
    STATUS_PROCESSING,
    STATUS_SENT,
    STATUS_DELIVERED,
    STATUS_FAILED,
    STATUS_UNCERTAIN,
    STATUS_SKIPPED,
)

# Programación (spec 32): cada hora en punto de 07:00 a 20:00 (zona `APP_TIMEZONE`), ventana [ahora, ahora + 24 h).
# Fuera de ese horario no se encola nada, para no escribir a los pacientes de noche.
FIRST_RUN_HOUR = 7
LAST_RUN_HOUR = 20
WINDOW = timedelta(hours=24)

# Un mensaje del paciente se considera posible respuesta al recordatorio durante este plazo tras el envío.
REPLY_CONTEXT = timedelta(hours=36)

# Cola: reintentos con espera exponencial; un trabajo `processing` sin avance se considera interrumpido.
MAX_ATTEMPTS = 3
RETRY_BASE_SECONDS = 60
STALE_PROCESSING = timedelta(minutes=10)
BATCH_SIZE = 20

NEUTRAL_REASON = "Atención odontológica"
MAX_REASON_LENGTH = 120
