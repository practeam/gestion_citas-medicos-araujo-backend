"""Agente (spec 29): contexto, fábrica de modelos, prompt y ejecución con Strands sobre un modelo falso."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.modules.agent.agent_exceptions import AgentConfigurationError, AgentTimeoutError
from app.modules.agent.runtime.context_builder import (
    STAFF_PREFIX,
    TEMPLATE_TEXT,
    UNSUPPORTED_TEXT,
    ChatTurn,
    build_input,
)
from app.modules.agent.runtime.conversation_agent import StrandsConversationAgent
from app.modules.agent.runtime.model_factory import build_model
from app.modules.agent.runtime.prompts import build_system_prompt
from app.modules.conversations.conversation_constants import HANDOFF_REASONS


def settings(**overrides) -> Settings:
    values = {"database_url": "sqlite+pysqlite://", "jwt_secret_key": "x" * 40}
    values.update(overrides)
    return Settings(_env_file=None, **values)


def msg(direction, sender, content, message_type="text", status="received"):
    return SimpleNamespace(
        direction=direction, sender_type=sender, content=content, message_type=message_type, delivery_status=status
    )


def inbound(content, message_type="text"):
    return msg("inbound", "person", content, message_type)


def outbound(sender, content, message_type="text", status="sent"):
    return msg("outbound", sender, content, message_type, status)


# --- contexto -------------------------------------------------------------------------------------


def test_history_and_last_user_message_are_separated():
    data = build_input([inbound("Hola"), outbound("ai", "¡Hola!"), inbound("Quiero info")])
    assert data.history == [ChatTurn("user", "Hola"), ChatTurn("assistant", "¡Hola!")]
    assert data.user_text == "Quiero info"


def test_burst_of_user_messages_is_joined_into_one_turn():
    data = build_input([inbound("Hola"), inbound("quiero una cita"), inbound("para mañana")])
    assert data.history == []
    assert data.user_text == "Hola\nquiero una cita\npara mañana"


def test_nothing_to_answer_when_the_last_message_is_not_inbound():
    assert build_input([inbound("Hola"), outbound("ai", "¡Hola!")]) is None
    assert build_input([]) is None


def test_staff_messages_are_marked_so_the_model_knows_it_did_not_say_them():
    data = build_input([inbound("Hola"), outbound("staff", "Buenas tardes"), inbound("gracias")])
    assert data.history[1] == ChatTurn("assistant", STAFF_PREFIX + "Buenas tardes")


def test_templates_failed_messages_and_media_are_described_not_dumped():
    data = build_input(
        [
            outbound("staff", "recordatorio_cita", "template"),
            inbound("", "image"),
            outbound("ai", "no salió", status="failed"),
            inbound("hola"),
        ]
    )
    assert data.history == []  # empieza por el usuario: el turno inicial del asistente se descarta
    assert data.user_text == f"{UNSUPPORTED_TEXT}\nhola"
    assert TEMPLATE_TEXT not in data.user_text


def test_history_always_starts_with_a_user_turn_and_alternates_roles():
    data = build_input([outbound("staff", "Hola"), outbound("ai", "¿Algo más?"), inbound("sí"), outbound("ai", "ok"), inbound("gracias")])
    assert [turn.role for turn in data.history] == ["user", "assistant"]


# --- fábrica de modelos ---------------------------------------------------------------------------


def test_unknown_provider_and_missing_model_id_fail_clearly():
    with pytest.raises(AgentConfigurationError, match="MODEL_ID"):
        build_model(settings(agent_model_provider="anthropic", agent_model_id=""))
    bad = settings()
    object.__setattr__(bad, "agent_model_provider", "inventado")
    with pytest.raises(AgentConfigurationError, match="desconocido"):
        build_model(bad)


@pytest.mark.parametrize("provider", ["anthropic", "openai", "deepseek", "kimi", "gemini"])
def test_providers_that_need_a_key_fail_without_it(provider):
    with pytest.raises(AgentConfigurationError, match="AGENT_API_KEY"):
        build_model(settings(agent_model_provider=provider, agent_model_id="modelo"))


def test_anthropic_model_is_built_from_configuration():
    model = build_model(
        settings(agent_model_provider="anthropic", agent_model_id="claude-x", agent_api_key="k", agent_max_tokens=300)
    )
    config = model.get_config()
    assert config["model_id"] == "claude-x" and config["max_tokens"] == 300


def test_missing_provider_extra_is_reported_with_the_install_command(monkeypatch):
    from app.modules.agent.runtime import model_factory

    def boom(_settings):
        raise ImportError("no instalado")

    monkeypatch.setitem(model_factory._BUILDERS, "ollama", boom)
    with pytest.raises(AgentConfigurationError, match=r"strands-agents\[ollama\]"):
        build_model(settings(agent_model_provider="ollama", agent_model_id="llama3"))


@pytest.mark.parametrize(
    "provider,url", [("deepseek", "https://api.deepseek.com"), ("kimi", "https://api.moonshot.ai/v1")]
)
def test_openai_compatible_providers_use_their_own_base_url(provider, url):
    pytest.importorskip("openai")
    model = build_model(settings(agent_model_provider=provider, agent_model_id="m", agent_api_key="k"))
    assert str(model.client_args["base_url"]) == url
    custom = build_model(
        settings(agent_model_provider=provider, agent_model_id="m", agent_api_key="k", agent_api_base_url="http://proxy/v1")
    )
    assert custom.client_args["base_url"] == "http://proxy/v1"


def test_ollama_needs_no_key():
    pytest.importorskip("ollama")
    model = build_model(settings(agent_model_provider="ollama", agent_model_id="llama3", agent_api_base_url="http://h:11434"))
    assert model.get_config()["model_id"] == "llama3"


# --- prompt ---------------------------------------------------------------------------------------


def test_prompt_carries_clinic_local_date_and_rules_but_no_personal_data():
    prompt = build_system_prompt("Clínica Sonrisa", datetime(2026, 12, 1, 15, 30))
    assert "Clínica Sonrisa" in prompt and "martes 01/12/2026" in prompt and "15:30" in prompt
    assert all(reason in prompt for reason in HANDOFF_REASONS)
    assert "request_human_handoff" in prompt


# --- Strands con un modelo falso -------------------------------------------------------------------


def _fake_model(turns):
    """Modelo de Strands que emite turnos guionados: texto o llamada a una herramienta."""
    from strands.models import Model

    class FakeModel(Model):
        def __init__(self):
            self.turns = list(turns)
            self.seen: list = []
            self.delay = 0.0

        def update_config(self, **config):
            pass

        def get_config(self):
            return {}

        async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
            raise NotImplementedError

        async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
            import asyncio

            self.seen.append(messages)
            await asyncio.sleep(self.delay)
            turn = self.turns.pop(0)
            yield {"messageStart": {"role": "assistant"}}
            if turn[0] == "text":
                yield {"contentBlockDelta": {"delta": {"text": turn[1]}}}
                yield {"contentBlockStop": {}}
                yield {"messageStop": {"stopReason": "end_turn"}}
            else:
                yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": "t1", "name": turn[1]}}}}
                yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(turn[2])}}}}
                yield {"contentBlockStop": {}}
                yield {"messageStop": {"stopReason": "tool_use"}}
            yield {
                "metadata": {"usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2}, "metrics": {"latencyMs": 1}}
            }

    return FakeModel()


def _data():
    return build_input([inbound("Hola"), outbound("ai", "¡Hola!"), inbound("Quiero hablar con alguien")])


def test_strands_agent_returns_the_text_reply_and_receives_the_history():
    model = _fake_model([("text", "Con gusto te ayudo.")])
    result = StrandsConversationAgent(settings(), model=model).run(_data(), "sistema")
    assert result.reply_text == "Con gusto te ayudo." and result.handoff is False
    sent = model.seen[0]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert sent[0]["content"][0]["text"] == "Hola"


def test_handoff_tool_sets_a_structured_result_not_parsed_from_text():
    model = _fake_model([("tool", "request_human_handoff", {"reason": "user_requested_human"}), ("text", "Te paso con una persona.")])
    result = StrandsConversationAgent(settings(), model=model).run(_data(), "sistema")
    assert result.handoff is True and result.handoff_reason == "user_requested_human"
    assert result.reply_text == "Te paso con una persona."


def test_unknown_handoff_reason_becomes_other():
    model = _fake_model([("tool", "request_human_handoff", {"reason": "porque_si"}), ("text", "Ok")])
    result = StrandsConversationAgent(settings(), model=model).run(_data(), "sistema")
    assert result.handoff_reason == "other"


def test_tool_calls_are_capped_per_turn():
    calls = [("tool", "request_human_handoff", {"reason": "other"})] * 3 + [("text", "Listo")]
    model = _fake_model(calls)
    result = StrandsConversationAgent(settings(agent_max_tool_iterations=1), model=model).run(_data(), "sistema")
    assert result.reply_text == "Listo"  # las llamadas posteriores a la primera se cancelaron sin romper el turno


def test_timeout_raises_agent_timeout_error():
    model = _fake_model([("text", "tarde")])
    model.delay = 2.0
    agent = StrandsConversationAgent(settings(agent_timeout_seconds=1), model=model)
    with pytest.raises(AgentTimeoutError):
        agent.run(_data(), "sistema")
