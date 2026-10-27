# Estados de la cita (spec 17).
STATUS_PENDING = "pending"
STATUS_CONFIRMED = "confirmed"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"

# Por defecto `pending` y `confirmed` ocupan agenda; `cancelled` y `completed` no bloquean nuevas citas.
BLOCKING_STATUSES = (STATUS_PENDING, STATUS_CONFIRMED)

# Matriz de transiciones permitidas; no hay reactivación ordinaria desde estados finales.
ALLOWED_TRANSITIONS = {
    STATUS_PENDING: (STATUS_CONFIRMED, STATUS_CANCELLED),
    STATUS_CONFIRMED: (STATUS_COMPLETED, STATUS_CANCELLED),
    STATUS_COMPLETED: (),
    STATUS_CANCELLED: (),
}
