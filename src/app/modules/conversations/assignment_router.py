from fastapi import APIRouter, Depends, Path, Query, Response

from app.modules.auth.auth_dependencies import require_permission
from app.modules.conversations.conversation_constants import Channel, ConversationStatus
from app.modules.conversations.conversation_dependencies import get_assignment_service
from app.modules.conversations.schemas.assignment_schemas import (
    AssignedConversationResponse,
    AssignmentCreateRequest,
    AssignmentResponse,
)
from app.modules.conversations.schemas.conversation_schemas import ConversationResponse
from app.modules.conversations.services.assignment_service import AssignmentService
from app.shared.pagination.page import PageParams, PageResult
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Rutas completas según la spec 21; se incluye sin prefijo en `api/routes.py`.
# Asignar no implica autorización para leer la conversación (no hay autenticación todavía).
router = APIRouter()

ConversationId = Path(gt=0, description="Identificador de la conversación")
AssignmentId = Path(gt=0, description="Identificador de la asignación")
StaffMemberId = Path(gt=0, description="Identificador del miembro del personal")


@router.get(
    "/conversations/{conversation_id}/assignments",
    dependencies=[require_permission("conversation.read")],
    response_model=ApiResponse[list[AssignmentResponse]],
    summary="Historial de asignaciones de una conversación",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_assignments(
    conversation_id: int = ConversationId, service: AssignmentService = Depends(get_assignment_service)
):
    items = service.list_for_conversation(conversation_id)
    return success_response(
        [AssignmentResponse.model_validate(a) for a in items], "Asignaciones obtenidas correctamente"
    )


@router.post(
    "/conversations/{conversation_id}/assignments",
    dependencies=[require_permission("conversation.assign")],
    response_model=ApiResponse[AssignmentResponse],
    status_code=201,
    summary="Asignar o transferir una conversación",
    responses={**error_responses(401, 403, 404, 409, 422, 500), 200: {"description": "Ya estaba asignada a ese trabajador"}},
)
def assign_conversation(
    response: Response,
    body: AssignmentCreateRequest,
    conversation_id: int = ConversationId,
    service: AssignmentService = Depends(get_assignment_service),
):
    assignment, created = service.assign(conversation_id, body.staff_member_id)
    code = 201 if created else 200
    response.status_code = code
    message = "Conversación asignada correctamente" if created else "La conversación ya estaba asignada a ese miembro del personal"
    return success_response(AssignmentResponse.model_validate(assignment), message, code)


@router.patch(
    "/conversation-assignments/{assignment_id}/end",
    dependencies=[require_permission("conversation.assign")],
    response_model=ApiResponse[AssignmentResponse],
    summary="Terminar una asignación",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def end_assignment(
    assignment_id: int = AssignmentId, service: AssignmentService = Depends(get_assignment_service)
):
    assignment = service.end(assignment_id)
    return success_response(
        AssignmentResponse.model_validate(assignment), "Asignación terminada correctamente"
    )


@router.get(
    "/staff-members/{staff_member_id}/conversations",
    dependencies=[require_permission("conversation.read")],
    response_model=ApiResponse[PageResult[AssignedConversationResponse]],
    summary="Conversaciones actualmente asignadas a un miembro del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_staff_member_conversations(
    staff_member_id: int = StaffMemberId,
    page_params: PageParams = Depends(),
    status: ConversationStatus | None = Query(default=None),
    channel: Channel | None = Query(default=None),
    service: AssignmentService = Depends(get_assignment_service),
):
    rows, total = service.list_assigned_to(
        staff_member_id, status, channel, page_params.page, page_params.page_size
    )
    items = [
        AssignedConversationResponse(
            **ConversationResponse.model_validate(conversation).model_dump(),
            assignment_id=assignment.id,
            assigned_at=assignment.assigned_at,
        )
        for conversation, assignment in rows
    ]
    result = PageResult[AssignedConversationResponse](
        items=items, total=total, page=page_params.page, page_size=page_params.page_size
    )
    return success_response(result, "Conversaciones obtenidas correctamente")
