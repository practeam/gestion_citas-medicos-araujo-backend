"""Composición del módulo: único punto donde se conectan el agente, el envío por WhatsApp y la cola."""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.modules.agent.runtime.conversation_agent import ConversationAgent, StrandsConversationAgent
from app.modules.agent.runtime.context_builder import AgentInput
from app.modules.agent.runtime.prompts import BOOKING_SECTION
from app.modules.agent.tools.appointment_tools import ToolRuntime, build_appointment_tools
from app.modules.agent.services.agent_dispatch_service import AgentDispatchService
from app.modules.agent.services.agent_run_service import AgentRunService
from app.modules.conversations.conversation_constants import SENDER_AI
from app.modules.whatsapp.services.outbound_service import OutboundService
from app.modules.whatsapp.whatsapp_dependencies import get_object_storage, get_whatsapp_client
from app.shared.database.session import SessionLocal, get_db


class WhatsAppReplySender:
    """Envía las respuestas del agente por el mismo `OutboundService` del personal, como `ai`."""

    def __init__(self, outbound: OutboundService) -> None:
        self._outbound = outbound

    def send_text(self, conversation_id: int, text: str) -> None:
        self._outbound.send_text(conversation_id, text, sender_type=SENDER_AI)


def build_dispatch_service(session: Session, settings: Settings) -> AgentDispatchService:
    return AgentDispatchService(session, settings)


def build_run_service(session: Session, agent: ConversationAgent) -> AgentRunService:
    settings = get_settings()
    outbound = OutboundService(session, get_whatsapp_client(), get_object_storage())
    return AgentRunService(session, settings, agent, WhatsAppReplySender(outbound), prompt_sections=[BOOKING_SECTION])


def build_agent(settings: Settings | None = None, session_factory=SessionLocal) -> ConversationAgent:
    """Crea el agente con sus herramientas de citas (spec 30) y valida la configuración del modelo.

    Cada herramienta abre su propia sesión con `session_factory`, de modo que el turno del modelo (que corre en
    otro hilo) nunca comparte la sesión del worker.
    """
    settings = settings or get_settings()

    def tools_for(data: AgentInput, request_handoff):
        return build_appointment_tools(ToolRuntime(data.conversation_id, session_factory, settings, request_handoff))

    return StrandsConversationAgent(settings, extra_tools=tools_for)


def get_dispatch_service(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> AgentDispatchService:
    return build_dispatch_service(db, settings)
