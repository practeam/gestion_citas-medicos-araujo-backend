from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.reminders.reminder_constants import STATUSES
from app.shared.database.base import Base, TimestampMixin
from app.shared.database.types import UTCDateTime

_STATUS_LIST = ", ".join(f"'{status}'" for status in STATUSES)


class AppointmentReminder(TimestampMixin, Base):
    """Recordatorio de una cita y, a la vez, trabajo de la cola persistente de envíos.

    No duplica datos de la cita ni del paciente: el contenido se arma al enviar a partir de ellos.
    """

    __tablename__ = "appointment_reminder"
    __table_args__ = (
        # Idempotencia en la base de datos: una cita no puede tener dos recordatorios del mismo tipo.
        UniqueConstraint(
            "appointment_id", "reminder_type", name="uq_appointment_reminder_appointment_id_reminder_type"
        ),
        CheckConstraint(f"status IN ({_STATUS_LIST})", name="status_valid"),
        CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
        # Cola: trabajos `queued` listos para procesar, en orden.
        Index("ix_appointment_reminder_status_next_attempt_at", "status", "next_attempt_at"),
        # Los estados de entrega de Meta llegan por el `wamid`.
        Index("ix_appointment_reminder_external_message_id", "external_message_id"),
    )

    id: Mapped[int] = mapped_column(Identity(always=False), primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointment.id", ondelete="RESTRICT"))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient.id", ondelete="RESTRICT"))
    reminder_type: Mapped[str] = mapped_column(String(30))
    channel: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))
    scheduled_at: Mapped[datetime] = mapped_column(UTCDateTime())  # instante de la ejecución que lo generó
    queued_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    locked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    external_message_id: Mapped[str | None] = mapped_column(String(255))
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(255))  # código o motivo; nunca datos personales
