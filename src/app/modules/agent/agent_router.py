from typing import Literal

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings, get_settings
from app.modules.agent.agent_dependencies import get_dispatch_service
from app.modules.agent.agent_exceptions import AgentNotEnabledError
from app.modules.agent.services.agent_dispatch_service import AgentDispatchService
from app.modules.auth.auth_dependencies import require_permission
from app.modules.conversations.conversation_constants import HANDLER_AI
from app.modules.conversations.conversation_dependencies import get_conversation_service
from app.modules.conversations.schemas.conversation_schemas import ConversationResponse
from app.modules.conversations.services.conversation_service import ConversationService
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Rutas completas según la spec 29; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

ConversationId = Path(gt=0, description="Identificador de la conversación")


class HandlerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handler: Literal["ai", "staff"]


@router.put(
    "/conversations/{conversation_id}/handler",
    dependencies=[require_permission("message.send")],
    response_model=ApiResponse[ConversationResponse],
    summary="Cambiar el responsable de la conversación (IA o personal)",
    description=(
        "`staff` pausa la IA y da por atendida la derivación pendiente. `ai` termina la asignación activa, "
        "limpia la derivación y, si el último mensaje del contacto no tiene respuesta, hace que la IA lo atienda."
    ),
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
def set_conversation_handler(
    body: HandlerRequest,
    conversation_id: int = ConversationId,
    conversations: ConversationService = Depends(get_conversation_service),
    dispatch: AgentDispatchService = Depends(get_dispatch_service),
    settings: Settings = Depends(get_settings),
):
    if body.handler == HANDLER_AI and not settings.agent_enabled:
        raise AgentNotEnabledError()
    conversation = conversations.set_handler(conversation_id, body.handler)
    if body.handler == HANDLER_AI:
        dispatch.resume(conversation)
    return success_response(
        ConversationResponse.model_validate(conversation), "Responsable de la conversación actualizado correctamente"
    )
