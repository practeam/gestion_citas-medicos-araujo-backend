from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.conversations.conversation_constants import Channel, ConversationStatus
from app.modules.conversations.conversation_dependencies import get_conversation_service
from app.modules.conversations.schemas.conversation_schemas import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationStatusRequest,
)
from app.modules.conversations.services.conversation_service import ConversationService
from app.shared.pagination.page import PageParams, PageResult, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response
from app.shared.schemas.temporal import UTCDatetime

# Rutas completas según la spec 19; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

ConversationId = Path(gt=0, description="Identificador de la conversación")
PersonId = Path(gt=0, description="Identificador de la persona")
ConversationList = ApiResponse[PageResult[ConversationResponse]]


class ListFilters:
    def __init__(
        self,
        page_params: PageParams = Depends(),
        channel: Channel | None = Query(default=None),
        status: ConversationStatus | None = Query(default=None),
        started_from: UTCDatetime | None = Query(default=None, description="Iniciadas desde este instante"),
        started_to: UTCDatetime | None = Query(default=None, description="Iniciadas antes de este instante"),
        sort_by: Literal["id", "started_at"] = Query(default="started_at"),
        order: SortOrder = Query(default="desc"),
    ) -> None:
        self.page_params = page_params
        self.kwargs = {
            "channel": channel, "status": status, "started_from": started_from, "started_to": started_to,
            "sort_by": sort_by, "order": order, "page": page_params.page, "page_size": page_params.page_size,
        }  # fmt: skip


def _page(items, total, filters: ListFilters) -> PageResult[ConversationResponse]:
    return PageResult[ConversationResponse](
        items=[ConversationResponse.model_validate(i) for i in items],
        total=total,
        page=filters.page_params.page,
        page_size=filters.page_params.page_size,
    )


@router.post(
    "/conversations",
    dependencies=[require_permission("conversation.create")],
    response_model=ApiResponse[ConversationResponse],
    status_code=201,
    summary="Crear una conversación (uso interno)",
    responses=error_responses(401, 403, 422, 500),
)
def create_conversation(
    body: ConversationCreateRequest, service: ConversationService = Depends(get_conversation_service)
):
    conversation = service.create(body.person_id, body.channel)
    return success_response(
        ConversationResponse.model_validate(conversation), "Conversación creada correctamente", 201
    )


@router.get(
    "/conversations",
    dependencies=[require_permission("conversation.read")],
    response_model=ConversationList,
    summary="Listar conversaciones (filtros por persona, canal, estado y rango)",
    responses=error_responses(401, 403, 422, 500),
)
def list_conversations(
    filters: ListFilters = Depends(),
    person_id: int | None = Query(default=None, gt=0),
    service: ConversationService = Depends(get_conversation_service),
):
    items, total = service.list(person_id=person_id, **filters.kwargs)
    return success_response(_page(items, total, filters), "Conversaciones obtenidas correctamente")


@router.get(
    "/conversations/{conversation_id}",
    dependencies=[require_permission("conversation.read")],
    response_model=ApiResponse[ConversationResponse],
    summary="Obtener una conversación por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_conversation(
    conversation_id: int = ConversationId, service: ConversationService = Depends(get_conversation_service)
):
    return success_response(
        ConversationResponse.model_validate(service.get(conversation_id)),
        "Conversación obtenida correctamente",
    )


@router.patch(
    "/conversations/{conversation_id}/status",
    dependencies=[require_permission("conversation.update")],
    response_model=ApiResponse[ConversationResponse],
    summary="Cerrar o reabrir una conversación",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_conversation_status(
    body: ConversationStatusRequest,
    conversation_id: int = ConversationId,
    service: ConversationService = Depends(get_conversation_service),
):
    conversation = service.set_status(conversation_id, body.status)
    return success_response(
        ConversationResponse.model_validate(conversation), "Estado de la conversación actualizado correctamente"
    )


@router.get(
    "/persons/{person_id}/conversations",
    dependencies=[require_permission("conversation.read")],
    response_model=ConversationList,
    summary="Listar las conversaciones de una persona",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_person_conversations(
    person_id: int = PersonId,
    filters: ListFilters = Depends(),
    service: ConversationService = Depends(get_conversation_service),
):
    items, total = service.list_for_person(person_id, **filters.kwargs)
    return success_response(_page(items, total, filters), "Conversaciones obtenidas correctamente")
