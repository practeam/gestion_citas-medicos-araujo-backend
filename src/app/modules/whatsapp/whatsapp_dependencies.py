from functools import lru_cache

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.modules.whatsapp.clients.whatsapp_client import WhatsAppClient
from app.modules.whatsapp.services.media_service import MediaService
from app.modules.whatsapp.services.outbound_service import OutboundService
from app.modules.whatsapp.services.webhook_service import WebhookService
from app.shared.database.session import get_db
from app.shared.storage.r2_storage import LazyR2Storage, R2Storage


def get_whatsapp_settings() -> Settings:
    return get_settings()


@lru_cache
def _shared_client() -> WhatsAppClient:
    """Un único cliente HTTP reutilizable (con su pool de conexiones) para toda la aplicación."""
    return WhatsAppClient(get_settings())


def get_whatsapp_client() -> WhatsAppClient:
    return _shared_client()


def get_object_storage() -> R2Storage:
    return LazyR2Storage()  # type: ignore[return-value]


async def get_raw_body(request: Request) -> bytes:
    """Cuerpo sin interpretar: la firma de Meta se calcula sobre los bytes exactos recibidos."""
    return await request.body()


def get_outbound_service(
    db: Session = Depends(get_db),
    client: WhatsAppClient = Depends(get_whatsapp_client),
    storage: R2Storage = Depends(get_object_storage),
) -> OutboundService:
    return OutboundService(db, client, storage)


def get_media_service(
    db: Session = Depends(get_db),
    client: WhatsAppClient = Depends(get_whatsapp_client),
    storage: R2Storage = Depends(get_object_storage),
) -> MediaService:
    return MediaService(db, client, storage)


def get_webhook_service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_whatsapp_settings),
    media: MediaService = Depends(get_media_service),
) -> WebhookService:
    return WebhookService(db, settings, media)
