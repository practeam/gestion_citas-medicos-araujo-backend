"""Fábrica de modelos de IA: el único lugar donde se nombra un proveedor (spec 29 §8.3).

Cada proveedor se importa de forma perezosa, de modo que solo hace falta instalar el extra del que se usa.
Añadir un proveedor = una función `_build_<proveedor>` y su entrada en `_BUILDERS`.
"""

from collections.abc import Callable
from typing import Any

from app.core.config import Settings
from app.modules.agent.agent_exceptions import AgentConfigurationError


def _require_api_key(settings: Settings) -> str:
    if not settings.agent_api_key:
        raise AgentConfigurationError(f"AGENT_API_KEY es obligatoria para el proveedor '{settings.agent_model_provider}'")
    return settings.agent_api_key


def _client_args(settings: Settings, with_base_url: bool = False) -> dict[str, Any]:
    args: dict[str, Any] = {"api_key": _require_api_key(settings), "timeout": settings.agent_timeout_seconds}
    if with_base_url and settings.agent_api_base_url:
        args["base_url"] = settings.agent_api_base_url
    return args


def _build_anthropic(settings: Settings) -> Any:
    from strands.models.anthropic import AnthropicModel

    return AnthropicModel(
        client_args=_client_args(settings),
        model_id=settings.agent_model_id,
        max_tokens=settings.agent_max_tokens,
        params={"temperature": settings.agent_temperature},
    )


def _build_openai(settings: Settings) -> Any:
    from strands.models.openai import OpenAIModel

    return OpenAIModel(
        client_args=_client_args(settings, with_base_url=True),
        model_id=settings.agent_model_id,
        params={"temperature": settings.agent_temperature, "max_completion_tokens": settings.agent_max_tokens},
    )


# DeepSeek y Kimi (Moonshot) exponen una API compatible con OpenAI: se usa el mismo cliente con su URL base.
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
KIMI_BASE_URL = "https://api.moonshot.ai/v1"


def _build_openai_compatible(settings: Settings, default_base_url: str) -> Any:
    from strands.models.openai import OpenAIModel

    args = _client_args(settings)
    args["base_url"] = settings.agent_api_base_url or default_base_url
    return OpenAIModel(
        client_args=args,
        model_id=settings.agent_model_id,
        params={"temperature": settings.agent_temperature, "max_tokens": settings.agent_max_tokens},
    )


def _build_deepseek(settings: Settings) -> Any:
    return _build_openai_compatible(settings, DEEPSEEK_BASE_URL)


def _build_kimi(settings: Settings) -> Any:
    return _build_openai_compatible(settings, KIMI_BASE_URL)


def _build_gemini(settings: Settings) -> Any:
    from strands.models.gemini import GeminiModel

    return GeminiModel(
        client_args={"api_key": _require_api_key(settings)},
        model_id=settings.agent_model_id,
        params={"temperature": settings.agent_temperature, "max_output_tokens": settings.agent_max_tokens},
    )


def _build_ollama(settings: Settings) -> Any:
    from strands.models.ollama import OllamaModel

    return OllamaModel(
        host=settings.agent_api_base_url or "http://localhost:11434",
        model_id=settings.agent_model_id,
        temperature=settings.agent_temperature,
        max_tokens=settings.agent_max_tokens,
    )


def _build_litellm(settings: Settings) -> Any:
    from strands.models.litellm import LiteLLMModel

    client_args: dict[str, Any] = {}
    if settings.agent_api_key:
        client_args["api_key"] = settings.agent_api_key
    if settings.agent_api_base_url:
        client_args["api_base"] = settings.agent_api_base_url
    return LiteLLMModel(
        client_args=client_args,
        model_id=settings.agent_model_id,
        params={"temperature": settings.agent_temperature, "max_tokens": settings.agent_max_tokens},
    )


def _build_bedrock(settings: Settings) -> Any:
    from strands.models import BedrockModel

    # Credenciales AWS estándar del entorno; `AGENT_API_KEY` es opcional (clave de API de Bedrock).
    extra: dict[str, Any] = {"api_key": settings.agent_api_key} if settings.agent_api_key else {}
    return BedrockModel(
        model_id=settings.agent_model_id,
        temperature=settings.agent_temperature,
        max_tokens=settings.agent_max_tokens,
        **extra,
    )


# Proveedores que no funcionan sin clave de API (Ollama, LiteLLM local y Bedrock no la exigen).
_KEY_REQUIRED = ("anthropic", "openai", "deepseek", "kimi", "gemini")

# Extra de Strands que aporta el cliente de cada proveedor.
_EXTRA = {"deepseek": "openai", "kimi": "openai"}

_BUILDERS: dict[str, Callable[[Settings], Any]] = {
    "anthropic": _build_anthropic,
    "openai": _build_openai,
    "deepseek": _build_deepseek,
    "kimi": _build_kimi,
    "gemini": _build_gemini,
    "ollama": _build_ollama,
    "litellm": _build_litellm,
    "bedrock": _build_bedrock,
}


def build_model(settings: Settings) -> Any:
    """Modelo de Strands según la configuración. Falla con un mensaje claro si algo falta."""
    builder = _BUILDERS.get(settings.agent_model_provider)
    if builder is None:
        raise AgentConfigurationError(f"Proveedor de modelo desconocido: '{settings.agent_model_provider}'")
    if not settings.agent_model_id:
        raise AgentConfigurationError("AGENT_MODEL_ID es obligatorio")
    if settings.agent_model_provider in _KEY_REQUIRED:
        _require_api_key(settings)  # antes de importar el proveedor: el error de configuración es el primero
    try:
        return builder(settings)
    except ImportError as exc:
        raise AgentConfigurationError(
            f"Falta instalar el soporte del proveedor '{settings.agent_model_provider}' "
            f"(pip install 'strands-agents[{_EXTRA.get(settings.agent_model_provider, settings.agent_model_provider)}]')"
        ) from exc
