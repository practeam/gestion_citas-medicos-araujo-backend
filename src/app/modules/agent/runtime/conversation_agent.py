"""Interfaz propia del agente y su implementación con Strands Agents SDK (spec 29 §4.4).

Fuera de este paquete nadie importa Strands: el resto del sistema usa `ConversationAgent` y `AgentResult`.
"""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import Settings
from app.modules.agent.agent_exceptions import AgentTimeoutError
from app.modules.agent.runtime.context_builder import AgentInput
from app.modules.agent.runtime.model_factory import build_model
from app.modules.conversations.conversation_constants import HANDOFF_OTHER, HANDOFF_REASONS

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Resultado estructurado de un turno (spec 29 §6.4)."""

    reply_text: str | None = None
    handoff: bool = False
    handoff_reason: str | None = None


class ConversationAgent(Protocol):
    def run(self, data: AgentInput, system_prompt: str) -> AgentResult: ...


# Herramientas extra de un turno: reciben la entrada (conversación) y una función para pedir derivación.
ToolFactory = Callable[[AgentInput, Callable[[str], None]], list[Any]]


class StrandsConversationAgent:
    """Ejecuta un turno con Strands. El modelo se crea una vez (cliente y conexiones reutilizables)."""

    def __init__(self, settings: Settings, model: Any | None = None, extra_tools: ToolFactory | None = None) -> None:
        self._settings = settings
        self._model = model if model is not None else build_model(settings)
        self._extra_tools = extra_tools
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agent-turn")

    def run(self, data: AgentInput, system_prompt: str) -> AgentResult:
        future = self._executor.submit(self._run_turn, data, system_prompt)
        try:
            return future.result(timeout=self._settings.agent_timeout_seconds)
        except FutureTimeout as exc:
            future.cancel()
            raise AgentTimeoutError() from exc

    # ------------------------------------------------------------------------------------------

    def _run_turn(self, data: AgentInput, system_prompt: str) -> AgentResult:
        from strands import Agent, tool
        from strands.hooks import BeforeToolCallEvent

        result = AgentResult()
        calls = 0
        limit = self._settings.agent_max_tool_iterations

        @tool(name="request_human_handoff")
        def request_human_handoff(reason: str) -> str:
            """Pide que una persona del equipo continúe la conversación.

            Úsala cuando no puedas o no debas seguir (el usuario pide una persona, consulta médica, queja,
            tema ajeno a la clínica).

            Args:
                reason: Motivo; uno de los códigos indicados en tus reglas.
            """
            result.handoff = True
            result.handoff_reason = reason if reason in HANDOFF_REASONS else HANDOFF_OTHER
            return (
                "Derivación registrada. Despídete con un mensaje breve y cordial indicando que una persona "
                "del equipo continuará la atención."
            )

        def limit_tool_calls(event: BeforeToolCallEvent) -> None:
            nonlocal calls
            calls += 1
            if calls > limit:
                event.cancel_tool = "Se alcanzó el máximo de herramientas por turno. Responde con lo que ya sabes."

        def request_handoff(reason: str) -> None:
            result.handoff = True
            result.handoff_reason = reason if reason in HANDOFF_REASONS else HANDOFF_OTHER

        history = [{"role": turn.role, "content": [{"text": turn.text}]} for turn in data.history]
        tools = [request_human_handoff, *(self._extra_tools(data, request_handoff) if self._extra_tools else [])]
        agent = Agent(
            model=self._model,
            system_prompt=system_prompt,
            messages=history,
            tools=tools,
            hooks=[limit_tool_calls],
            callback_handler=None,  # sin salida por consola
        )
        response = agent(data.user_text)
        text = str(response).strip()
        result.reply_text = text or None
        return result
