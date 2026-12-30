"""Agente conversacional (spec 29): enganche del webhook, cola, ejecución, derivación y control del responsable.

El modelo se sustituye por un agente falso: se prueba el flujo y las reglas del código, no la inteligencia del modelo.
Nunca se envía un mensaje real (doble de WhatsApp) ni se llama a un proveedor de IA.
"""

import logging
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.main import app
from app.modules.agent.agent_constants import (
    TEXT_AGENT_ERROR,
    TEXT_UNSUPPORTED_MEDIA,
)
from app.modules.agent.agent_dependencies import WhatsAppReplySender
from app.modules.agent.repositories.agent_job_repository import AgentJobRepository
from app.modules.agent.runtime.conversation_agent import AgentResult
from app.modules.agent.services.agent_context_service import AgentContextService
from app.modules.agent.services.agent_run_service import AgentRunService
from app.modules.conversations.services.message_service import MessageService
from app.modules.reminders.services.reminder_service import ReminderService
from app.modules.whatsapp.services.outbound_service import OutboundService
from app.modules.whatsapp.whatsapp_dependencies import get_whatsapp_settings
from tests.integration.fakes import (
    contact,
    dumps,
    inbound_media,
    inbound_text,
    make_settings,
    sign,
    webhook_payload,
)
from tests.integration.helpers import assert_error, make_staff, ok

WEBHOOK = "/api/v1/webhooks/whatsapp"
CONVERSATIONS = "/api/v1/conversations"
SECRET_TEXT = "mi-dato-privado-12345"
_ids = {"n": 0}


def wamid() -> str:
    _ids["n"] += 1
    return f"wamid.AGENT{_ids['n']}"


class FakeAgent:
    """Agente guionado: devuelve resultados o lanza errores, y registra cada invocación."""

    def __init__(self, reply="Con gusto te ayudo.") -> None:
        self.calls: list = []
        self.script: list = []  # AgentResult o Exception, uno por llamada; vacío = respuesta por defecto
        self.reply = reply
        self.during = None  # función que se ejecuta "mientras el modelo trabaja"

    def run(self, data, system_prompt):
        self.calls.append((data, system_prompt))
        if self.during:
            self.during()
        outcome = self.script.pop(0) if self.script else AgentResult(reply_text=self.reply)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def agent() -> FakeAgent:
    return FakeAgent()


@pytest.fixture
def settings():
    return make_settings(agent_enabled=True, agent_default_handler="ai", agent_debounce_seconds=0, agent_orphan_after_seconds=1)


@pytest.fixture
def enabled(client, settings):
    """Cliente con el agente habilitado (el fixture `client` ya limpia los overrides al terminar)."""
    app.dependency_overrides[get_whatsapp_settings] = lambda: settings
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: settings
    return client


def deliver(client, messages, contacts="default"):
    payload = webhook_payload(messages=messages, contacts=[contact()] if contacts == "default" else contacts)
    body = dumps(payload)
    return client.post(WEBHOOK, content=body, headers={"Content-Type": "application/json", "X-Hub-Signature-256": sign(body)})


def sql(session_factory, statement: str, **params):
    with session_factory() as session:
        rows = session.execute(text(statement), params)
        data = [dict(row._mapping) for row in rows] if rows.returns_rows else []
        session.commit()
        return data


def jobs(session_factory):
    return sql(session_factory, "SELECT * FROM agent_job ORDER BY id")


def conversation_of(client) -> dict:
    return ok(client.get(CONVERSATIONS))["items"][0]


def messages_of(client, conversation_id):
    return ok(client.get(f"{CONVERSATIONS}/{conversation_id}/messages"))["items"]


def run_queue(session_factory, settings, agent, whatsapp, storage):
    with session_factory() as session:
        sender = WhatsAppReplySender(OutboundService(session, whatsapp, storage))
        return AgentRunService(session, settings, agent, sender).process_queue()


def run_orphans(session_factory, settings, agent, whatsapp, storage):
    with session_factory() as session:
        sender = WhatsAppReplySender(OutboundService(session, whatsapp, storage))
        return AgentRunService(session, settings, agent, sender).recover_orphans()


@pytest.fixture
def run(session_factory, settings, agent, whatsapp, storage):
    return lambda: run_queue(session_factory, settings, agent, whatsapp, storage)


# --- enganche del webhook y cola -----------------------------------------------------------------------


def test_with_the_agent_disabled_nothing_is_queued_and_the_conversation_stays_manual(client, session_factory):
    assert deliver(client, [inbound_text(wamid())]).status_code == 200
    assert jobs(session_factory) == []
    assert conversation_of(client)["handler"] == "staff"


def test_new_conversations_start_with_the_agent_and_enqueue_one_job(enabled, session_factory):
    deliver(enabled, [inbound_text(wamid())])
    assert conversation_of(enabled)["handler"] == "ai"
    assert [job["status"] for job in jobs(session_factory)] == ["queued"]


def test_default_handler_can_be_staff_even_with_the_agent_enabled(enabled, session_factory, settings):
    app.dependency_overrides[get_whatsapp_settings] = lambda: make_settings(agent_enabled=True, agent_default_handler="staff")
    deliver(enabled, [inbound_text(wamid())])
    assert conversation_of(enabled)["handler"] == "staff"
    assert jobs(session_factory) == []


def test_a_redelivered_event_does_not_enqueue_again(enabled, session_factory):
    message = inbound_text(wamid())
    deliver(enabled, [message])
    deliver(enabled, [message])
    assert len(jobs(session_factory)) == 1


def test_a_burst_of_messages_produces_a_single_response(enabled, session_factory, run, agent, whatsapp):
    deliver(enabled, [inbound_text(wamid(), "Hola"), inbound_text(wamid(), "quiero una cita"), inbound_text(wamid(), "para mañana")])
    assert len(jobs(session_factory)) == 1
    run()
    assert len(agent.calls) == 1
    assert agent.calls[0][0].user_text == "Hola\nquiero una cita\npara mañana"
    assert len(whatsapp.sent) == 1


def test_a_staff_conversation_is_never_queued(enabled, session_factory):
    deliver(enabled, [inbound_text(wamid())])
    conversation_id = conversation_of(enabled)["id"]
    ok(enabled.put(f"{CONVERSATIONS}/{conversation_id}/handler", json={"handler": "staff"}))
    sql(session_factory, "DELETE FROM agent_job")
    deliver(enabled, [inbound_text(wamid(), "otra cosa")])
    assert jobs(session_factory) == []


def test_assigning_the_conversation_stops_the_agent(enabled, session_factory):
    deliver(enabled, [inbound_text(wamid())])
    conversation_id = conversation_of(enabled)["id"]
    staff_id = make_staff(enabled)
    ok(enabled.post(f"{CONVERSATIONS}/{conversation_id}/assignments", json={"staff_member_id": staff_id}), 201)
    assert conversation_of(enabled)["handler"] == "staff"
    sql(session_factory, "DELETE FROM agent_job")
    deliver(enabled, [inbound_text(wamid(), "hola de nuevo")])
    assert jobs(session_factory) == []


def test_the_webhook_survives_a_failing_listener_and_the_worker_recovers_the_orphan(
    enabled, session_factory, settings, agent, whatsapp, storage, monkeypatch
):
    from app.modules.agent.services import agent_dispatch_service

    monkeypatch.setattr(
        agent_dispatch_service.AgentDispatchService, "on_inbound_message", lambda *_: (_ for _ in ()).throw(RuntimeError("cola caída"))
    )
    assert deliver(enabled, [inbound_text(wamid(), "¿Hay citas?")]).status_code == 200  # el mensaje no se pierde
    conversation_id = conversation_of(enabled)["id"]
    assert len(messages_of(enabled, conversation_id)) == 1 and jobs(session_factory) == []

    sql(session_factory, "UPDATE message SET created_at = :old", old=datetime.now(timezone.utc) - timedelta(minutes=5))
    assert run_orphans(session_factory, settings, agent, whatsapp, storage) == 1
    assert run_orphans(session_factory, settings, agent, whatsapp, storage) == 0  # ya cubierto: no se repite
    run_queue(session_factory, settings, agent, whatsapp, storage)
    assert len(whatsapp.sent) == 1


# --- ejecución ---------------------------------------------------------------------------------------


def test_the_reply_is_stored_as_ai_and_sent_through_whatsapp(enabled, session_factory, run, whatsapp):
    deliver(enabled, [inbound_text(wamid(), "Hola")])
    assert run() == 1
    conversation_id = conversation_of(enabled)["id"]
    reply = messages_of(enabled, conversation_id)[-1]
    assert reply["sender_type"] == "ai" and reply["direction"] == "outbound"
    assert reply["content"] == "Con gusto te ayudo." and reply["delivery_status"] == "sent"
    assert whatsapp.sent[0]["kind"] == "text"
    assert [job["status"] for job in jobs(session_factory)] == ["completed"]
    assert conversation_of(enabled)["handler"] == "ai"


def test_the_prompt_receives_the_clinic_context_and_the_staff_marker(enabled, session_factory, run, agent):
    deliver(enabled, [inbound_text(wamid(), "Hola")])
    run()
    prompt = agent.calls[0][1]
    assert "asistente virtual" in prompt and "hoy es" in prompt


def test_a_job_is_skipped_if_the_handler_changed_before_it_started(enabled, session_factory, run, agent, whatsapp):
    deliver(enabled, [inbound_text(wamid())])
    ok(enabled.put(f"{CONVERSATIONS}/{conversation_of(enabled)['id']}/handler", json={"handler": "staff"}))
    run()
    assert agent.calls == [] and whatsapp.sent == []
    assert [job["status"] for job in jobs(session_factory)] == ["skipped"]


def test_the_reply_is_discarded_if_staff_takes_over_while_the_model_works(enabled, session_factory, run, agent, whatsapp):
    deliver(enabled, [inbound_text(wamid())])
    conversation_id = conversation_of(enabled)["id"]

    def staff_takes_over():
        sql(session_factory, "UPDATE conversation SET handler = 'staff' WHERE id = :id", id=conversation_id)

    agent.during = staff_takes_over
    run()
    assert len(agent.calls) == 1 and whatsapp.sent == []
    assert len(messages_of(enabled, conversation_id)) == 1  # solo el mensaje del contacto
    assert jobs(session_factory)[0]["status"] == "skipped"


def test_a_reply_is_superseded_when_messages_arrive_while_the_agent_works(enabled, session_factory, run, agent, whatsapp):
    deliver(enabled, [inbound_text(wamid(), "Hola")])
    conversation_id = conversation_of(enabled)["id"]

    def new_message_arrives():
        with session_factory() as session:
            MessageService(session).record_inbound(conversation_id, "una cosa más", external_message_id=wamid())

    agent.during = new_message_arrives
    run()
    statuses = [job["status"] for job in jobs(session_factory)]
    assert statuses == ["skipped", "queued"] and whatsapp.sent == []
    assert jobs(session_factory)[0]["last_error"] == "superseded"

    run()  # sigue escribiendo: la segunda vez sí se responde, para no dejarlo sin respuesta
    assert len(whatsapp.sent) == 1
    assert [job["status"] for job in jobs(session_factory)] == ["skipped", "completed", "queued"]

    agent.during = None
    run()
    assert len(whatsapp.sent) == 2 and agent.calls[-1][0].user_text == "una cosa más"
    assert [job["status"] for job in jobs(session_factory)] == ["skipped", "completed", "completed"]


@pytest.mark.parametrize("effect", ["booking", "handoff"])
def test_a_reply_with_effects_is_sent_even_if_new_messages_arrive(enabled, session_factory, run, agent, whatsapp, effect):
    deliver(enabled, [inbound_text(wamid(), "Sí, confirmo")])
    conversation_id = conversation_of(enabled)["id"]

    def during():
        with session_factory() as session:
            MessageService(session).record_inbound(conversation_id, "gracias", external_message_id=wamid())
            if effect == "booking":
                service = AgentContextService(session)
                context = service.get(conversation_id)
                context.bookings_today += 1
                service.save(context)

    agent.during = during
    if effect == "handoff":
        agent.script = [AgentResult(reply_text="Te atenderá una persona.", handoff=True, handoff_reason="complaint")]
    run()
    assert len(whatsapp.sent) == 1 and jobs(session_factory)[0]["status"] == "completed"
    if effect == "booking":  # y el mensaje que llegó entretanto también se responde
        agent.during = None
        run()
        assert len(whatsapp.sent) == 2 and agent.calls[-1][0].user_text == "gracias"


def test_a_template_button_is_handled_as_text(enabled, session_factory, run, agent):
    button = {"from": "51987654321", "id": wamid(), "timestamp": str(int(time.time())), "type": "button", "button": {"payload": "SI", "text": "Asistiré"}}
    deliver(enabled, [button])
    run()
    conversation = conversation_of(enabled)
    assert agent.calls[0][0].user_text == "Asistiré" and conversation["handler"] == "ai"
    assert messages_of(enabled, conversation["id"])[0]["message_type"] == "text"


def test_the_agent_knows_about_a_recent_reminder(enabled, session_factory, run, agent, monkeypatch):
    seen = []

    def recent(self, person_id, contact_id, now=None):
        seen.append(contact_id)
        return datetime(2026, 11, 12, 10, 0)

    deliver(enabled, [inbound_text(wamid(), "Sí")])
    run()
    assert "Recordatorio reciente" not in agent.calls[0][1]
    monkeypatch.setattr(ReminderService, "recent_for_contact", recent)
    deliver(enabled, [inbound_text(wamid(), "Sí")])
    run()
    assert "jueves 12/11/2026 a las 10:00" in agent.calls[1][1] and seen == ["51987654321"]


@pytest.mark.parametrize(
    "message",
    [
        lambda: inbound_media(wamid(), "image", "MEDIA-1", "image/jpeg"),
        lambda: inbound_media(wamid(), "audio", "MEDIA-2", "audio/ogg"),
        lambda: inbound_media(wamid(), "document", "MEDIA-3", "application/pdf", filename="a.pdf"),
        lambda: {"from": "51987654321", "id": wamid(), "timestamp": str(int(time.time())), "type": "sticker", "sticker": {"id": "S"}},
    ],
)
def test_media_and_unsupported_messages_hand_off_without_invoking_the_model(enabled, session_factory, run, agent, whatsapp, message):
    deliver(enabled, [message()])
    run()
    assert agent.calls == []
    conversation = conversation_of(enabled)
    assert conversation["handler"] == "staff" and conversation["handoff_reason"] == "unsupported_media"
    assert conversation["handoff_requested_at"] is not None
    assert messages_of(enabled, conversation["id"])[-1]["content"] == TEXT_UNSUPPORTED_MEDIA


def test_a_blank_message_is_ignored(enabled, session_factory, run, agent, whatsapp):
    deliver(enabled, [inbound_text(wamid(), "   ")])
    run()
    assert agent.calls == [] and whatsapp.sent == []
    assert jobs(session_factory)[0]["status"] == "skipped"
    assert run_orphans_count(session_factory) == 0


def run_orphans_count(session_factory) -> int:
    with session_factory() as session:
        return len(AgentJobRepository(session).find_orphans(datetime.now(timezone.utc) + timedelta(hours=1), 10))


# --- derivación --------------------------------------------------------------------------------------


def test_a_handoff_sends_the_courtesy_message_and_leaves_the_conversation_pending_for_staff(enabled, session_factory, run, agent, whatsapp):
    agent.script = [AgentResult(reply_text="Te paso con una persona.", handoff=True, handoff_reason="user_requested_human")]
    deliver(enabled, [inbound_text(wamid(), "Quiero hablar con alguien")])
    run()
    conversation = conversation_of(enabled)
    assert conversation["handler"] == "staff"
    assert conversation["handoff_reason"] == "user_requested_human" and conversation["handoff_requested_at"]
    assert whatsapp.sent and messages_of(enabled, conversation["id"])[-1]["sender_type"] == "ai"
    inbox = ok(enabled.get(f"{CONVERSATIONS}/inbox", params={"handoff_pending": "true"}))["items"]
    assert [item["id"] for item in inbox] == [conversation["id"]]
    assert inbox[0]["handoff_reason"] == "user_requested_human" and inbox[0]["assigned_staff_member_id"] is None


def test_handoff_pending_and_handler_filters_in_the_inbox(enabled, session_factory, run, agent):
    deliver(enabled, [inbound_text(wamid(), "Hola")])
    run()
    inbox = lambda **params: ok(enabled.get(f"{CONVERSATIONS}/inbox", params=params))["items"]  # noqa: E731
    assert len(inbox(handler="ai")) == 1 and inbox(handler="staff") == [] and inbox(handoff_pending="true") == []


def test_staff_writing_pauses_the_ai_and_clears_the_pending_handoff(enabled, session_factory, run, agent):
    agent.script = [AgentResult(reply_text="Te paso.", handoff=True, handoff_reason="complaint")]
    deliver(enabled, [inbound_text(wamid(), "Estoy molesto")])
    run()
    conversation_id = conversation_of(enabled)["id"]
    ok(enabled.put(f"{CONVERSATIONS}/{conversation_id}/handler", json={"handler": "ai"}))  # vuelve a la IA…
    sql(session_factory, "UPDATE conversation SET handler = 'ai' WHERE id = :id", id=conversation_id)
    ok(enabled.post(f"{CONVERSATIONS}/{conversation_id}/messages", json={"content": "Hola, soy del equipo"}), 201)
    conversation = conversation_of(enabled)
    assert conversation["handler"] == "staff" and conversation["handoff_requested_at"] is None


# --- fallos del modelo -------------------------------------------------------------------------------


def test_a_model_failure_is_retried_with_a_delay_then_succeeds(enabled, session_factory, run, agent, whatsapp):
    agent.script = [TimeoutError("modelo lento")]
    deliver(enabled, [inbound_text(wamid())])
    run()
    job = jobs(session_factory)[0]
    assert job["status"] == "queued" and job["attempt_count"] == 1 and job["last_error"] == "TimeoutError"
    assert whatsapp.sent == []
    sql(session_factory, "UPDATE agent_job SET next_attempt_at = :now", now=datetime.now(timezone.utc) - timedelta(seconds=1))
    run()
    assert jobs(session_factory)[0]["status"] == "completed" and len(whatsapp.sent) == 1


def test_exhausted_retries_hand_off_with_an_apology_and_never_leave_silence(enabled, session_factory, run, agent, settings, whatsapp):
    agent.script = [RuntimeError("caído")] * settings.agent_max_attempts
    deliver(enabled, [inbound_text(wamid())])
    for _ in range(settings.agent_max_attempts):
        sql(session_factory, "UPDATE agent_job SET next_attempt_at = :now", now=datetime.now(timezone.utc) - timedelta(seconds=1))
        run()
    job = jobs(session_factory)[0]
    assert job["status"] == "failed" and job["attempt_count"] == settings.agent_max_attempts
    conversation = conversation_of(enabled)
    assert conversation["handler"] == "staff" and conversation["handoff_reason"] == "agent_error"
    assert messages_of(enabled, conversation["id"])[-1]["content"] == TEXT_AGENT_ERROR


def test_an_empty_model_reply_counts_as_a_failure(enabled, session_factory, run, agent):
    agent.script = [AgentResult(reply_text=None)]
    deliver(enabled, [inbound_text(wamid())])
    run()
    assert jobs(session_factory)[0]["last_error"] == "empty_reply"


def test_a_whatsapp_send_failure_hands_off_instead_of_retrying_blindly(enabled, session_factory, run, whatsapp):
    from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError

    whatsapp.send_error = WhatsAppApiError(131000, "boom")
    deliver(enabled, [inbound_text(wamid())])
    run()
    assert jobs(session_factory)[0]["status"] == "failed"
    conversation = conversation_of(enabled)
    assert conversation["handler"] == "staff" and conversation["handoff_reason"] == "agent_error"
    assert messages_of(enabled, conversation["id"])[-1]["delivery_status"] == "failed"


def test_the_hourly_reply_limit_hands_off(enabled, session_factory, agent, settings, whatsapp, storage):
    limited = make_settings(agent_enabled=True, agent_debounce_seconds=0, agent_max_replies_per_hour=1)
    app.dependency_overrides[get_whatsapp_settings] = lambda: limited
    deliver(enabled, [inbound_text(wamid(), "uno")])
    run_queue(session_factory, limited, agent, whatsapp, storage)
    deliver(enabled, [inbound_text(wamid(), "dos")])
    run_queue(session_factory, limited, agent, whatsapp, storage)
    assert len(agent.calls) == 1  # el segundo turno ya no invoca al modelo
    conversation = conversation_of(enabled)
    assert conversation["handler"] == "staff" and conversation["handoff_reason"] == "repeated_failure"


# --- cola --------------------------------------------------------------------------------------------


def test_a_job_can_only_be_claimed_once(enabled, session_factory):
    deliver(enabled, [inbound_text(wamid())])
    job_id = jobs(session_factory)[0]["id"]
    now = datetime.now(timezone.utc)
    with session_factory() as first, session_factory() as second:
        assert AgentJobRepository(first).claim(job_id, now) is True
        first.commit()
        assert AgentJobRepository(second).claim(job_id, now) is False


def test_stale_processing_jobs_return_to_the_queue(enabled, session_factory, settings, agent, whatsapp, storage):
    deliver(enabled, [inbound_text(wamid())])
    sql(
        session_factory,
        "UPDATE agent_job SET status = 'processing', locked_at = :old",
        old=datetime.now(timezone.utc) - timedelta(seconds=settings.agent_lock_timeout_seconds + 30),
    )
    with session_factory() as session:
        sender = WhatsAppReplySender(OutboundService(session, whatsapp, storage))
        assert AgentRunService(session, settings, agent, sender).recover_stale() == 1
    assert jobs(session_factory)[0]["status"] == "queued"


def test_only_one_active_job_per_conversation_is_enforced_by_the_database(enabled, session_factory):
    from sqlalchemy.exc import IntegrityError

    deliver(enabled, [inbound_text(wamid())])
    row = jobs(session_factory)[0]
    with pytest.raises(IntegrityError):
        sql(
            session_factory,
            "INSERT INTO agent_job (conversation_id, trigger_message_id, status, attempt_count) "
            "VALUES (:c, :m, 'queued', 0)",
            c=row["conversation_id"],
            m=row["trigger_message_id"],
        )


# --- API del responsable -----------------------------------------------------------------------------


def test_returning_the_conversation_to_the_ai_ends_the_assignment_and_answers_the_pending_message(
    enabled, session_factory, run, agent, whatsapp
):
    deliver(enabled, [inbound_text(wamid())])
    conversation_id = conversation_of(enabled)["id"]
    sql(session_factory, "DELETE FROM agent_job")
    staff_id = make_staff(enabled)
    ok(enabled.post(f"{CONVERSATIONS}/{conversation_id}/assignments", json={"staff_member_id": staff_id}), 201)

    result = ok(enabled.put(f"{CONVERSATIONS}/{conversation_id}/handler", json={"handler": "ai"}))
    assert result["handler"] == "ai"
    assert sql(session_factory, "SELECT ended_at FROM conversation_assignment")[0]["ended_at"] is not None
    assert [job["status"] for job in jobs(session_factory)] == ["queued"]  # el mensaje sin respuesta se retoma
    run()
    assert len(whatsapp.sent) == 1


def test_handler_endpoint_errors(enabled, client, session_factory, settings):
    assert_error(enabled.put(f"{CONVERSATIONS}/999/handler", json={"handler": "ai"}), 404)
    assert_error(enabled.put(f"{CONVERSATIONS}/1/handler", json={"handler": "robot"}), 422)
    deliver(enabled, [inbound_text(wamid())])
    conversation_id = conversation_of(enabled)["id"]
    ok(enabled.patch(f"{CONVERSATIONS}/{conversation_id}/status", json={"status": "closed"}))
    assert_error(enabled.put(f"{CONVERSATIONS}/{conversation_id}/handler", json={"handler": "ai"}), 409)

    disabled = make_settings(agent_enabled=False)
    app.dependency_overrides[get_whatsapp_settings] = lambda: disabled
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: disabled
    assert_error(enabled.put(f"{CONVERSATIONS}/{conversation_id}/handler", json={"handler": "ai"}), 503)


def test_handler_endpoint_requires_authentication_and_permission(anon_client):
    assert anon_client.put(f"{CONVERSATIONS}/1/handler", json={"handler": "staff"}).status_code == 401


# --- privacidad --------------------------------------------------------------------------------------


def test_no_log_contains_the_text_of_the_messages(enabled, session_factory, run, agent, caplog):
    agent.script = [AgentResult(reply_text="Respuesta confidencial-xyz", handoff=True, handoff_reason="other")]
    with caplog.at_level(logging.DEBUG):
        deliver(enabled, [inbound_text(wamid(), SECRET_TEXT)])
        run()
    logged = "\n".join(f"{record.getMessage()} {record.__dict__}" for record in caplog.records)
    assert SECRET_TEXT not in logged and "confidencial-xyz" not in logged
    assert any(getattr(record, "event", "") == "agent.reply_sent" for record in caplog.records)
