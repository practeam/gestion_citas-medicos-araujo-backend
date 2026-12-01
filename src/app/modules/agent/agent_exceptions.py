from app.core.exceptions import AppError


class AgentNotEnabledError(AppError):
    status_code = 503
    default_message = "El agente conversacional no está habilitado"


class AgentConfigurationError(Exception):
    """Configuración del modelo incompleta o inválida (se detecta al arrancar el worker)."""


class AgentTimeoutError(Exception):
    """El modelo no respondió dentro de `AGENT_TIMEOUT_SECONDS`."""
