"""Proveedor de recordatorios por WhatsApp: reutiliza el cliente y la configuración del módulo `whatsapp`.

No crea otro cliente HTTP ni guarda credenciales. En modo de prueba envía la plantilla genérica
(`hello_world`, sin parámetros personalizados); en modo definitivo, la plantilla de recordatorio aprobada
por Meta con sus cuatro parámetros (paciente, fecha, hora, motivo).
"""

import logging
from typing import Any

from app.core.config import Settings
from app.modules.reminders.reminder_constants import CHANNEL_WHATSAPP
from app.modules.reminders.providers.notification_provider import NotificationError, ReminderNotification
from app.modules.whatsapp.clients.whatsapp_client import Recipient, WhatsAppClient
from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError, WhatsAppNotConfiguredError

logger = logging.getLogger(__name__)

RATE_LIMITED = 429


class WhatsAppNotificationProvider:
    channel = CHANNEL_WHATSAPP

    def __init__(self, client: WhatsAppClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings

    @property
    def is_configured(self) -> bool:
        s = self._settings
        template = s.whatsapp_reminder_test_template if s.whatsapp_reminder_test_mode else s.whatsapp_reminder_template
        return self._client.is_configured and bool(template)

    def send_reminder(self, notification: ReminderNotification) -> str:
        name, language, components = self._template_for(notification)
        try:
            return self._client.send_template(Recipient.from_contact_id(notification.recipient), name, language, components)
        except WhatsAppNotConfiguredError as exc:
            raise NotificationError("provider_not_configured", retryable=True) from exc
        except WhatsAppApiError as exc:
            raise self._translate(exc) from exc

    def _template_for(self, n: ReminderNotification) -> tuple[str, str, list[dict[str, Any]] | None]:
        s = self._settings
        if s.whatsapp_reminder_test_mode:
            # `hello_world` no admite parámetros personalizados: no se envían componentes.
            return s.whatsapp_reminder_test_template, s.whatsapp_reminder_test_language, None
        values = (n.patient_name, n.appointment_date, n.appointment_time, n.reason)
        components = [{"type": "body", "parameters": [{"type": "text", "text": value} for value in values]}]
        return s.whatsapp_reminder_template, s.whatsapp_reminder_language, components

    @staticmethod
    def _translate(exc: WhatsAppApiError) -> NotificationError:
        if exc.outcome_unknown:
            return NotificationError("outcome_unknown", outcome_unknown=True)
        if exc.status is None:
            return NotificationError("connection_error", retryable=True)  # la solicitud no llegó a Meta
        if exc.status == RATE_LIMITED:
            return NotificationError("rate_limited", retryable=True)
        return NotificationError(f"meta_error_{exc.code or exc.status}")
