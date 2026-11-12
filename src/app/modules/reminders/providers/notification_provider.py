"""Contrato común de los proveedores de notificación (cómo se entrega un recordatorio).

La lógica de negocio decide qué se envía y a quién; el proveedor decide cómo se entrega. Un canal nuevo
(email, Telegram) implementa este contrato sin tocar la elegibilidad, la consulta de citas ni el proceso.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ReminderNotification:
    """Datos del recordatorio, ya listos para presentar y sin referencias a ningún canal."""

    recipient: str  # destino en el canal (para WhatsApp, el número en dígitos)
    patient_name: str
    appointment_date: str  # `dd/mm/aaaa`, en la zona horaria de la aplicación
    appointment_time: str  # `HH:MM`
    reason: str  # procedimientos de la cita, motivo o un texto neutral


class NotificationError(Exception):
    """Fallo de entrega. `code` es un identificador técnico (nunca datos personales ni texto del proveedor).

    - `retryable`: la solicitud no llegó a salir o fue rechazada por límite de tasa; se puede reintentar.
    - `outcome_unknown`: pudo haberse enviado (p. ej. tiempo de espera); no debe reintentarse a ciegas.
    - Sin ninguno de los dos: rechazo definitivo; reintentar no cambiaría el resultado.
    """

    def __init__(self, code: str, retryable: bool = False, outcome_unknown: bool = False) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.outcome_unknown = outcome_unknown


class NotificationProvider(Protocol):
    channel: str

    @property
    def is_configured(self) -> bool: ...

    def send_reminder(self, notification: ReminderNotification) -> str:
        """Entrega el recordatorio y devuelve el identificador del mensaje en el proveedor."""
        ...
