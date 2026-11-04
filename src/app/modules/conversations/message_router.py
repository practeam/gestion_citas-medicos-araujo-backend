from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.conversations.conversation_dependencies import get_message_service
from app.modules.conversations.schemas.message_schemas import (
    DeliveryStatus,
    DeliveryStatusRequest,
    Direction,
    MessageResponse,
    OutboundMessageCreateRequest,
    SenderType,
)
from app.modules.conversations.services.message_service import MessageService
from app.shared.pagination.page import PageParams, PageResult, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Rutas completas según la spec 20; se incluye sin prefijo en `api/routes.py`.
# El webhook de entrada (`POST /webhooks/{provider}/messages`) no está implementado: depende del
# contrato y la firma del proveedor, que aún no están definidos.
router = APIRouter()

ConversationId = Path(gt=0, description="Identificador de la conversación")
MessageId = Path(gt=0, description="Identificador del mensaje")
BASE = "/conversations/{conversation_id}/messages"


@router.get(
    BASE,
    dependencies=[require_permission("message.read")],
    response_model=ApiResponse[PageResult[MessageResponse]],
    summary="Listar los mensajes de una conversación",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_messages(
    conversation_id: int = ConversationId,
    page_params: PageParams = Depends(),
    direction: Direction | None = Query(default=None),
    sender_type: SenderType | None = Query(default=None),
    delivery_status: DeliveryStatus | None = Query(default=None),
    order: SortOrder = Query(default="asc", description="Orden cronológico"),
    service: MessageService = Depends(get_message_service),
):
    items, total = service.list(
        conversation_id, direction, sender_type, delivery_status, order, page_params.page, page_params.page_size
    )
    result = PageResult[MessageResponse](
        items=[MessageResponse.model_validate(m) for m in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Mensajes obtenidos correctamente")


@router.get(
    BASE + "/{message_id}",
    dependencies=[require_permission("message.read")],
    response_model=ApiResponse[MessageResponse],
    summary="Obtener un mensaje de la conversación",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_message(
    conversation_id: int = ConversationId,
    message_id: int = MessageId,
    service: MessageService = Depends(get_message_service),
):
    return success_response(
        MessageResponse.model_validate(service.get(conversation_id, message_id)),
        "Mensaje obtenido correctamente",
    )


@router.post(
    BASE,
    dependencies=[require_permission("message.send")],
    response_model=ApiResponse[MessageResponse],
    status_code=201,
    summary="Crear un mensaje saliente interno (queda en cola)",
    responses=error_responses(401, 403, 404, 422, 500),
)
def create_outbound_message(
    body: OutboundMessageCreateRequest,
    conversation_id: int = ConversationId,
    service: MessageService = Depends(get_message_service),
):
    message = service.create_outbound(conversation_id, body.content, body.sender_type)
    return success_response(MessageResponse.model_validate(message), "Mensaje creado correctamente", 201)


@router.patch(
    "/messages/{message_id}/delivery-status",
    dependencies=[require_permission("message.update")],
    response_model=ApiResponse[MessageResponse],
    summary="Actualizar el estado de entrega desde el resultado del proveedor",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_delivery_status(
    body: DeliveryStatusRequest,
    message_id: int = MessageId,
    service: MessageService = Depends(get_message_service),
):
    message = service.update_delivery_status(message_id, body.delivery_status, body.occurred_at)
    return success_response(
        MessageResponse.model_validate(message), "Estado de entrega actualizado correctamente"
    )
