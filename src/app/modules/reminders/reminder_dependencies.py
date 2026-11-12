from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.reminders.providers.whatsapp_notification_provider import WhatsAppNotificationProvider
from app.modules.reminders.services.reminder_service import ReminderService
from app.modules.whatsapp.whatsapp_dependencies import get_whatsapp_client


def build_reminder_service(session: Session) -> ReminderService:
    """Compone el servicio con el proveedor de WhatsApp (cliente y configuración ya existentes).

    Es el único punto donde se elige el canal: otro proveedor se incorporaría aquí.
    """
    settings = get_settings()
    provider = WhatsAppNotificationProvider(get_whatsapp_client(), settings)
    return ReminderService(session, provider, settings.app_timezone)
