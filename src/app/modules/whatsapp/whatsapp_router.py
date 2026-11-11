import hmac
import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.auth.auth_dependencies import require_permission
from app.modules.conversations.conversation_constants import MESSAGE_TYPE_DOCUMENT
from app.modules.conversations.schemas.message_schemas import MessageResponse, OutboundMessageCreateRequest
from app.modules.whatsapp.schemas.whatsapp_schemas import TemplateMessageRequest, WebhookPayload, WebhookResult
from app.modules.whatsapp.services.media_service import MediaService
from app.modules.whatsapp.services.outbound_service import OutboundService
from app.modules.whatsapp.services.webhook_service import WebhookService
from app.modules.whatsapp.whatsapp_constants import MAX_UPLOAD_BYTES, kind_for_mime
from app.modules.whatsapp.whatsapp_dependencies import (
    get_media_service,
    get_outbound_service,
    get_raw_body,
    get_webhook_service,
    get_whatsapp_settings,
)
from app.modules.whatsapp.whatsapp_exceptions import (
    MediaValidationError,
    WebhookSignatureError,
    WebhookVerificationError,
    WhatsAppNotConfiguredError,
)
from app.modules.whatsapp.whatsapp_signature import SIGNATURE_HEADER, is_valid_signature
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

logger = logging.getLogger(__name__)

# Rutas completas; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

ConversationId = Path(gt=0, description="Identificador de la conversación")
MessageId = Path(gt=0, description="Identificador del mensaje")
MESSAGES = "/conversations/{conversation_id}/messages"


# --- webhook de Meta (público: se autentica con el verify token y la firma, no con el JWT del personal) ---
# Excepción documentada al contrato HTTP interno: Meta exige responder la verificación con el
# `hub.challenge` en texto plano; el resto de respuestas usa el envoltorio común.


@router.get(
    "/webhooks/whatsapp",
    response_class=PlainTextResponse,
    summary="Verificación del webhook por Meta (hub.challenge)",
    responses=error_responses(403, 503),
)
def verify_webhook(
    mode: str | None = Query(default=None, alias="hub.mode"),
    verify_token: str | None = Query(default=None, alias="hub.verify_token", max_length=256),
    challenge: str | None = Query(default=None, alias="hub.challenge", max_length=256),
    settings: Settings = Depends(get_whatsapp_settings),
):
    logger.info(
        "Webhook verification requested",
        extra={"event": "whatsapp.verify_requested", "hub_mode": mode, "has_token": verify_token is not None},
    )
    if not settings.whatsapp_verify_token:
        logger.warning("WhatsApp verify token not configured", extra={"event": "whatsapp.not_configured", "missing": "verify_token"})
        raise WhatsAppNotConfiguredError()
    if (
        mode != "subscribe"
        or challenge is None
        or verify_token is None
        or not hmac.compare_digest(verify_token.encode(), settings.whatsapp_verify_token.encode())
    ):
        logger.warning(
            "Webhook verification rejected",
            extra={
                "event": "whatsapp.verify_rejected",
                "hub_mode": mode,
                "has_challenge": challenge is not None,
                "has_token": verify_token is not None,
            },
        )
        raise WebhookVerificationError()
    logger.info("Webhook verified", extra={"event": "whatsapp.verified"})
    return PlainTextResponse(challenge)


@router.post(
    "/webhooks/whatsapp",
    response_model=ApiResponse[WebhookResult],
    summary="Recepción de eventos de WhatsApp (mensajes y estados)",
    description=(
        "Valida la firma `X-Hub-Signature-256` con el App Secret sobre el cuerpo crudo antes de interpretarlo. "
        "El procesamiento es idempotente: Meta puede reenviar el mismo evento."
    ),
    responses=error_responses(403, 500, 503),
)
def receive_webhook(
    request: Request,
    body: bytes = Depends(get_raw_body),
    settings: Settings = Depends(get_whatsapp_settings),
    service: WebhookService = Depends(get_webhook_service),
):
    signature = request.headers.get(SIGNATURE_HEADER)
    # Nunca se registran el cuerpo, la firma ni el secreto: solo datos para saber qué llegó y por qué se rechazó.
    logger.info(
        "Webhook received",
        extra={
            "event": "whatsapp.webhook_received",
            "body_bytes": len(body),
            "has_signature": signature is not None,
            "signature_format_ok": bool(signature and signature.startswith("sha256=")),
        },
    )
    if not settings.whatsapp_app_secret:
        logger.warning("WhatsApp app secret not configured", extra={"event": "whatsapp.not_configured", "missing": "app_secret"})
        raise WhatsAppNotConfiguredError()
    if not is_valid_signature(settings.whatsapp_app_secret, body, signature):
        logger.warning(
            "Webhook signature rejected",
            extra={
                "event": "whatsapp.signature_rejected",
                "body_bytes": len(body),
                "has_signature": signature is not None,
                "hint": "revise WHATSAPP_APP_SECRET (App Secret de la app, no el token) y que ningún proxy altere el cuerpo",
            },
        )
        raise WebhookSignatureError()
    try:
        payload = WebhookPayload.model_validate_json(body)
    except ValidationError:
        # Firma válida pero estructura inesperada: se registra y se confirma para no provocar reintentos inútiles.
        logger.warning("Webhook payload not understood", extra={"event": "whatsapp.bad_payload", "body_bytes": len(body)})
        return success_response(
            WebhookResult(messages_processed=0, messages_duplicated=0, statuses_processed=0), "Evento ignorado"
        )
    return success_response(service.process(payload), "Evento recibido correctamente")


# --- envío (personal autenticado) ------------------------------------------------------------------


@router.post(
    MESSAGES,
    dependencies=[require_permission("message.send")],
    response_model=ApiResponse[MessageResponse],
    status_code=201,
    summary="Enviar un mensaje de texto por WhatsApp",
    description="Solo dentro de las 24 horas posteriores al último mensaje del contacto; fuera de ese plazo use una plantilla.",
    responses=error_responses(401, 403, 404, 409, 422, 502, 503),
)
def send_text_message(
    body: OutboundMessageCreateRequest,
    conversation_id: int = ConversationId,
    service: OutboundService = Depends(get_outbound_service),
):
    message = service.send_text(conversation_id, body.content)
    return success_response(MessageResponse.model_validate(message), "Mensaje enviado correctamente", 201)


@router.post(
    MESSAGES + "/media",
    dependencies=[require_permission("message.send")],
    response_model=ApiResponse[MessageResponse],
    status_code=201,
    summary="Enviar una imagen, audio o documento por WhatsApp",
    description="`multipart/form-data` con `file` y, opcionalmente, `caption` (no aplica a audios).",
    responses=error_responses(401, 403, 404, 409, 422, 502, 503),
)
def send_media_message(
    conversation_id: int = ConversationId,
    file: UploadFile = File(description="Imagen (JPEG/PNG/WebP), audio o documento admitido por WhatsApp"),
    caption: str | None = Form(default=None, max_length=1024),
    service: OutboundService = Depends(get_outbound_service),
):
    content = file.file.read(MAX_UPLOAD_BYTES + 1)  # lectura acotada: nunca se carga un archivo ilimitado
    if len(content) > MAX_UPLOAD_BYTES:
        raise MediaValidationError("El archivo supera el tamaño máximo permitido")
    message = service.send_media(conversation_id, content, file.content_type, file.filename, caption)
    return success_response(MessageResponse.model_validate(message), "Archivo enviado correctamente", 201)


@router.post(
    MESSAGES + "/template",
    dependencies=[require_permission("message.send")],
    response_model=ApiResponse[MessageResponse],
    status_code=201,
    summary="Enviar una plantilla aprobada de WhatsApp",
    description="Las plantillas pueden enviarse en cualquier momento, también fuera de la ventana de 24 horas.",
    responses=error_responses(401, 403, 404, 422, 502, 503),
)
def send_template_message(
    body: TemplateMessageRequest,
    conversation_id: int = ConversationId,
    service: OutboundService = Depends(get_outbound_service),
):
    message = service.send_template(conversation_id, body.template_name, body.language_code, body.components)
    return success_response(MessageResponse.model_validate(message), "Plantilla enviada correctamente", 201)


# --- archivos (el bucket es privado: el backend es el intermediario) -----------------------------------


@router.get(
    MESSAGES + "/{message_id}/media",
    dependencies=[require_permission("message.read")],
    summary="Descargar el archivo adjunto de un mensaje",
    response_class=Response,
    responses=error_responses(401, 403, 404, 409, 502, 503),
)
def get_message_media(
    conversation_id: int = ConversationId,
    message_id: int = MessageId,
    service: MediaService = Depends(get_media_service),
):
    stored = service.get_file(conversation_id, message_id)
    kind = kind_for_mime(stored.mime_type)
    disposition = "attachment" if kind == MESSAGE_TYPE_DOCUMENT else "inline"
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Disposition": disposition
        + (f"; filename*=UTF-8''{quote(stored.file_name)}" if stored.file_name else ""),
    }
    return Response(content=stored.content, media_type=stored.mime_type, headers=headers)
