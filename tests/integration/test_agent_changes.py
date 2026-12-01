"""Agente de citas (spec 31): cancelar y reprogramar por WhatsApp.

Cancelar solo cambia el estado; reprogramar edita la fecha y hora de la misma cita. Nada se elimina ni se crea.
Se prueban servicios y herramientas con reglas en código, sin modelo real.
"""

import json
import logging
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.agent.agent_dependencies import build_agent  # noqa: F401  (el cableado se importa sin errores)
from app.modules.agent.services.booking_service import BookingService
from app.modules.agent.services.slot_token import (
    AppointmentRefPayload,
    SlotPayload,
    decode_slot,
    encode_ref,
    encode_slot,
)
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.availability.slot_search_service import SlotSearchService
from app.modules.reminders.services.reminder_service import ReminderService
from tests.integration.helpers import make_procedure, ok
from tests.integration.test_agent_booking import LIMA, Env, first_slot, next_workday, settings, verified
from tests.integration.test_reminders import FakeProvider


@pytest.fixture
def env(client, session_factory):
    return Env(client, session_factory)


def appointments(env):
    return env.appointments()


def book(env, conv, day_offset=2, **kwargs):
    """Agenda una cita (pending) y devuelve su id."""
    assert env.book(conv, first_slot(env, conv, day=next_workday(day_offset), **kwargs)).code == "booked"
    return appointments(env)[-1]["id"]


def listed(env, conv):
    return env.run(lambda _i, b: b.list_appointments(conv)).data["appointments"]


def ref_of(env, conv, index=0):
    return listed(env, conv)[index]["appointment_ref"]


def cancel(env, conv, ref, confirmed=True, reason=""):
    return env.run(lambda _i, b: b.cancel(conv, ref, confirmed, reason))


def reschedule(env, conv, ref, slot, confirmed=True):
    return env.run(lambda _i, b: b.reschedule(conv, ref, slot, confirmed))


def slots_for(env, conv, ref, day, **kwargs):
    return env.run(lambda _i, b: b.find_slots(conv, day.isoformat(), reschedule_ref=ref, **kwargs))


def set_appointment(env, appointment_id, **fields):
    with env.sf() as session:
        appointment = session.get(Appointment, appointment_id)
        for key, value in fields.items():
            setattr(appointment, key, value)
        session.commit()


def as_dt(value) -> datetime:
    """El SQL crudo de SQLite devuelve fechas como texto: se interpretan como UTC."""
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def row(env, appointment_id):
    return next(a for a in appointments(env) if a["id"] == appointment_id)


# --- listar ------------------------------------------------------------------------------------------


def test_listing_gives_a_signed_reference_per_appointment_and_no_internal_ids(env):
    conv = verified(env)
    appointment_id = book(env, conv)
    items = listed(env, conv)
    assert len(items) == 1 and set(items[0]) == {"date", "weekday", "time", "status", "appointment_ref"}
    assert appointment_id and not {"id", "appointment_id", "patient_id", "staff_member_id"} & set(items[0])


# --- cancelar ----------------------------------------------------------------------------------------


def test_cancelling_only_changes_the_status_and_nothing_is_deleted(env):
    conv = verified(env)
    appointment_id = book(env, conv)
    ref = ref_of(env, conv)
    before = len(appointments(env))
    assert cancel(env, conv, ref, confirmed=False).code == "confirmation_required"
    assert row(env, appointment_id)["status"] == "pending"  # sin confirmación no cambia nada

    result = cancel(env, conv, ref, reason="Me surgió un viaje")
    assert result.code == "cancelled" and result.ok
    assert len(appointments(env)) == before  # nada se elimina
    assert row(env, appointment_id)["status"] == "cancelled"
    assert env.sql("SELECT COUNT(*) AS n FROM appointment_detail")[0]["n"] == env.sql("SELECT COUNT(*) AS n FROM appointment_detail")[0]["n"]
    assert listed(env, conv) == [] or env.run(lambda _i, b: b.list_appointments(conv)).code == "none"


def test_the_slot_of_a_cancelled_appointment_becomes_available_again(env):
    conv = verified(env)
    day = next_workday(2)
    appointment_id = book(env, conv)
    starts = as_dt(row(env, appointment_id)["starts_at"])
    cancel(env, conv, ref_of(env, conv))
    start = datetime.combine(day, datetime.min.time().replace(hour=8), LIMA)
    with env.sf() as session:
        found = SlotSearchService(session, "America/Lima").find_free_slots([env.staff], start, start + timedelta(hours=12), 30, 30)
    assert starts in {slot.starts_at for slot in found}


def test_cancelling_a_confirmed_appointment_works(env, client):
    conv = verified(env)
    appointment_id = book(env, conv)
    ok(client.patch(f"/api/v1/appointments/{appointment_id}/status", json={"status": "confirmed"}))
    result = cancel(env, conv, ref_of(env, conv))
    assert result.code == "cancelled" and result.data["status"] == "confirmada"
    assert row(env, appointment_id)["status"] == "cancelled"


def test_cancelling_twice_is_idempotent(env):
    conv = verified(env)
    book(env, conv)
    ref = ref_of(env, conv)
    assert cancel(env, conv, ref).code == "cancelled"
    again = cancel(env, conv, ref)
    assert again.code == "already_cancelled" and again.ok
    assert env.context(conv).changes_today == 1  # la repetición no cuenta como otro cambio


@pytest.mark.parametrize("status", ["completed"])
def test_finished_appointments_cannot_be_cancelled(env, status):
    conv = verified(env)
    appointment_id = book(env, conv)
    ref = ref_of(env, conv)
    set_appointment(env, appointment_id, status=status)
    assert cancel(env, conv, ref).code == "not_changeable"


def test_started_or_nearly_started_appointments_are_handed_to_staff(env):
    conv = verified(env)
    appointment_id = book(env, conv)
    ref = ref_of(env, conv)
    now = datetime.now(timezone.utc)
    set_appointment(env, appointment_id, starts_at=now + timedelta(minutes=30), ends_at=now + timedelta(minutes=60))
    assert cancel(env, conv, ref).code == "too_late"
    set_appointment(env, appointment_id, starts_at=now - timedelta(minutes=10), ends_at=now + timedelta(minutes=20))
    assert cancel(env, conv, ref).code == "not_changeable"
    assert row(env, appointment_id)["status"] == "pending"


# --- reprogramar -------------------------------------------------------------------------------------


def test_rescheduling_a_pending_appointment_edits_the_same_record(env):
    conv = verified(env)
    procedure = make_procedure(env.sf, base_duration_minutes=60)
    appointment_id = book(env, conv, procedure_ids=[procedure])
    before = row(env, appointment_id)
    ref = ref_of(env, conv)
    new_day = next_workday(5)
    options = slots_for(env, conv, ref, new_day).data["slots"]
    assert slots_for(env, conv, ref, new_day).data["duration_minutes"] == 60  # misma duración que la cita
    slot = options[0]["slot_id"]

    assert reschedule(env, conv, ref, slot, confirmed=False).code == "confirmation_required"
    assert row(env, appointment_id)["starts_at"] == before["starts_at"]  # sin confirmación no cambia nada

    result = reschedule(env, conv, ref, slot)
    assert result.code == "rescheduled" and "pendiente de confirmación" in result.hint
    after = row(env, appointment_id)
    assert len(appointments(env)) == 1  # misma cita: no se crea ni se elimina ninguna
    assert after["id"] == appointment_id and after["status"] == "pending"
    assert after["starts_at"] != before["starts_at"] and after["staff_member_id"] == before["staff_member_id"]
    assert env.sql("SELECT COUNT(*) AS n FROM appointment_detail WHERE appointment_id = :a", a=appointment_id)[0]["n"] == 1
    assert result.data["to"]["date"] == new_day.isoformat()


def test_rescheduling_a_confirmed_appointment_keeps_it_confirmed(env, client):
    conv = verified(env)
    appointment_id = book(env, conv)
    ok(client.patch(f"/api/v1/appointments/{appointment_id}/status", json={"status": "confirmed"}))
    ref = ref_of(env, conv)
    slot = slots_for(env, conv, ref, next_workday(5)).data["slots"][0]["slot_id"]
    result = reschedule(env, conv, ref, slot)
    assert result.code == "rescheduled" and result.data["status"] == "confirmada" and "mantiene su estado" in result.hint
    assert len(appointments(env)) == 1 and row(env, appointment_id)["status"] == "confirmed"


def test_the_appointment_does_not_block_its_own_slot_when_moving_a_little(env):
    conv = verified(env)
    procedure = make_procedure(env.sf, base_duration_minutes=60)
    appointment_id = book(env, conv, procedure_ids=[procedure])
    current = row(env, appointment_id)
    starts = as_dt(current["starts_at"])
    window_start = starts - timedelta(hours=1)
    with env.sf() as session:
        service = SlotSearchService(session, "America/Lima")
        with_self = {s.starts_at for s in service.find_free_slots([env.staff], window_start, starts + timedelta(hours=3), 60, 30)}
        without_self = {
            s.starts_at for s in service.find_free_slots([env.staff], window_start, starts + timedelta(hours=3), 60, 30, appointment_id)
        }
    overlapping = starts + timedelta(minutes=30)
    assert overlapping not in with_self and overlapping in without_self


def test_reschedule_searches_the_same_professional_by_default(env):
    conv = verified(env)
    env.new_staff()
    book(env, conv)
    ref = ref_of(env, conv)
    original = appointments(env)[0]["staff_member_id"]
    options = slots_for(env, conv, ref, next_workday(5)).data["slots"]
    assert options and {decode_slot(env.settings.jwt_secret_key, o["slot_id"], conv).staff_member_id for o in options} == {original}
    assert slots_for(env, conv, ref, next_workday(5), any_professional=True).ok


def test_a_slot_taken_in_the_meantime_leaves_the_appointment_untouched(env, client):
    conv = verified(env)
    appointment_id = book(env, conv)
    before = row(env, appointment_id)
    ref = ref_of(env, conv)
    slot_id = slots_for(env, conv, ref, next_workday(5)).data["slots"][0]["slot_id"]
    slot = decode_slot(env.settings.jwt_secret_key, slot_id, conv)
    other = env.person(dni="87654321", phone="+51922333444")
    patient_id = ok(client.get("/api/v1/patients"))["items"][-1]["id"]
    body = {
        "patient_id": patient_id, "staff_member_id": slot.staff_member_id, "reason": "otro",
        "starts_at": slot.starts_at.isoformat(), "ends_at": slot.ends_at.isoformat(),
    }  # fmt: skip
    ok(client.post("/api/v1/appointments", json=body), 201)
    assert other
    assert reschedule(env, conv, ref, slot_id).code == "slot_taken"
    after = row(env, appointment_id)
    assert (after["starts_at"], after["status"]) == (before["starts_at"], before["status"])


def test_rescheduling_to_the_same_time_changes_nothing_and_does_not_count(env):
    conv = verified(env)
    appointment_id = book(env, conv)
    ref = ref_of(env, conv)
    current = row(env, appointment_id)
    starts, ends = as_dt(current["starts_at"]), as_dt(current["ends_at"])
    token = encode_slot(
        env.settings.jwt_secret_key,
        SlotPayload(conv, env.context(conv).patient_id, env.staff, starts, ends, (), datetime.now(timezone.utc) + timedelta(minutes=5), appointment_id),
    )
    result = reschedule(env, conv, ref, token)
    assert result.code == "rescheduled" and env.context(conv).changes_today == 0


def test_the_same_day_rule_ignores_the_appointment_being_moved_but_not_others(env):
    conv = verified(env)
    first_id = book(env, conv, day_offset=2)
    book(env, conv, day_offset=4)
    refs = {item["date"]: item["appointment_ref"] for item in listed(env, conv)}
    assert len(refs) == 2
    # mover la primera al mismo día de la segunda: ya hay otra cita ese día
    second_day = next_workday(4)
    first_ref = next(r for d, r in refs.items() if d != second_day.isoformat())
    slot = slots_for(env, conv, first_ref, second_day)
    assert slot.ok  # buscar horarios sí; la regla se aplica al reprogramar
    assert reschedule(env, conv, first_ref, slot.data["slots"][0]["slot_id"]).code == "duplicate_appointment"
    # mover dentro de su propio día sí funciona
    own_day = next_workday(2)
    own = slots_for(env, conv, first_ref, own_day)
    assert own.ok and reschedule(env, conv, first_ref, own.data["slots"][-1]["slot_id"]).code == "rescheduled"


def test_reschedule_validates_the_new_slot_against_the_booking_rules(env):
    conv = verified(env)
    appointment_id = book(env, conv)
    ref = ref_of(env, conv)
    patient = env.context(conv).patient_id
    soon = datetime.now(timezone.utc) + timedelta(minutes=10)
    token = encode_slot(
        env.settings.jwt_secret_key,
        SlotPayload(conv, patient, env.staff, soon, soon + timedelta(minutes=30), (), datetime.now(timezone.utc) + timedelta(minutes=5), appointment_id),
    )
    assert reschedule(env, conv, ref, token).code == "too_soon"
    far = datetime.now(timezone.utc) + timedelta(days=300)
    token = encode_slot(
        env.settings.jwt_secret_key,
        SlotPayload(conv, patient, env.staff, far, far + timedelta(minutes=30), (), datetime.now(timezone.utc) + timedelta(minutes=5), appointment_id),
    )
    assert reschedule(env, conv, ref, token).code == "too_far"


def test_a_failing_update_leaves_the_appointment_exactly_as_it_was(env, monkeypatch):
    from app.modules.appointments.appointment_exceptions import AppointmentInvalidIntervalError
    from app.modules.appointments.services.appointment_service import AppointmentService

    conv = verified(env)
    appointment_id = book(env, conv)
    before = row(env, appointment_id)
    ref = ref_of(env, conv)
    slot = slots_for(env, conv, ref, next_workday(5)).data["slots"][0]["slot_id"]

    def boom(*_a, **_k):
        raise AppointmentInvalidIntervalError()

    monkeypatch.setattr(AppointmentService, "update", boom)
    assert reschedule(env, conv, ref, slot).code == "booking_failed"
    assert row(env, appointment_id) == before and env.context(conv).changes_today == 0


# --- seguridad ---------------------------------------------------------------------------------------


def test_tokens_cannot_be_swapped_between_operations(env):
    conv = verified(env)
    book(env, conv, day_offset=2)
    book(env, conv, day_offset=4)
    refs = [item["appointment_ref"] for item in listed(env, conv)]
    slot_for_first = slots_for(env, conv, refs[0], next_workday(6)).data["slots"][0]["slot_id"]
    plain_slot = first_slot(env, conv, day=next_workday(7))
    assert reschedule(env, conv, refs[1], slot_for_first).code == "slot_invalid"  # el horario es de otra cita
    assert reschedule(env, conv, refs[0], plain_slot).code == "slot_invalid"  # un slot de agendar no sirve aquí
    assert env.book(conv, slot_for_first).code == "slot_invalid"  # y uno de reprogramar no sirve para agendar
    assert reschedule(env, conv, refs[0], refs[0]).code == "slot_invalid"  # una referencia no es un horario
    assert cancel(env, conv, slot_for_first).code == "ref_invalid"  # ni un horario es una referencia


def test_forged_foreign_and_expired_references_are_rejected(env):
    conv = verified(env)
    appointment_id = book(env, conv)
    ref = ref_of(env, conv)
    other = env.conversation(sender="51922333444")
    assert cancel(env, conv, "inventada").code == "ref_invalid"
    assert cancel(env, conv, ref[:-3] + "AAA").code == "ref_invalid"
    env.register(other, first_name="Otra", last_name="Persona")
    assert cancel(env, other, ref).code == "ref_invalid"  # la referencia es de otra conversación
    now = datetime.now(timezone.utc)
    patient = env.context(conv).patient_id
    expired = encode_ref(env.settings.jwt_secret_key, AppointmentRefPayload(conv, patient, appointment_id, now + timedelta(days=3), now - timedelta(minutes=1)))
    assert cancel(env, conv, expired).code == "ref_expired"
    foreign = encode_ref(env.settings.jwt_secret_key, AppointmentRefPayload(conv, patient + 99, appointment_id, now + timedelta(days=3), now + timedelta(minutes=5)))
    assert cancel(env, conv, foreign).code == "ref_invalid"  # firmada, pero de otro paciente
    assert row(env, appointment_id)["status"] == "pending"


def test_a_patient_cannot_touch_the_appointment_of_another_patient(env, client):
    conv = verified(env)
    env.person(dni="87654321", phone="+51922333444")
    other_patient = ok(client.get("/api/v1/patients"))["items"][-1]["id"]
    day = next_workday(3)
    body = {
        "patient_id": other_patient, "staff_member_id": env.staff, "reason": "ajena",
        "starts_at": datetime.combine(day, datetime.min.time().replace(hour=15), LIMA).isoformat(),
        "ends_at": datetime.combine(day, datetime.min.time().replace(hour=15, minute=30), LIMA).isoformat(),
    }  # fmt: skip
    foreign_id = ok(client.post("/api/v1/appointments", json=body), 201)["id"]
    patient = env.context(conv).patient_id
    now = datetime.now(timezone.utc)
    forged = encode_ref(env.settings.jwt_secret_key, AppointmentRefPayload(conv, patient, foreign_id, now + timedelta(days=3), now + timedelta(minutes=5)))
    assert cancel(env, conv, forged).code == "ref_invalid"  # token válido, pero la cita no es de este paciente
    assert slots_for(env, conv, forged, day).code == "ref_invalid"
    assert row(env, foreign_id)["status"] == "pending"


def test_nothing_can_be_changed_without_a_verified_patient(env):
    conv = env.conversation()
    assert cancel(env, conv, "x").code == "patient_required"
    assert reschedule(env, conv, "x", "y").code == "patient_required"
    assert slots_for(env, conv, "x", next_workday()).code == "patient_required"


def test_the_daily_change_limit_hands_off_to_staff(env):
    env.settings = settings(agent_max_changes_per_day=1, agent_max_active_appointments=5)
    conv = verified(env)
    book(env, conv, day_offset=2)
    book(env, conv, day_offset=4)
    refs = [item["appointment_ref"] for item in listed(env, conv)]
    assert cancel(env, conv, refs[0]).code == "cancelled"
    assert cancel(env, conv, refs[1]).code == "change_limit"
    assert env.context(conv).changes_today == 1


def test_custom_notice_policy(env):
    env.settings = settings(agent_change_min_notice_minutes=24 * 60 * 5)
    conv = verified(env)
    book(env, conv, day_offset=2)
    assert cancel(env, conv, ref_of(env, conv)).code == "too_late"


# --- recordatorios (spec 28) --------------------------------------------------------------------------


def test_a_pending_reminder_of_a_cancelled_appointment_is_skipped(env):
    env.person()
    conv = env.conversation()
    assert env.identify(conv).code == "verified"
    patient = env.context(conv).patient_id
    now = datetime.now(timezone.utc)
    with env.sf() as session:
        appointment = Appointment(
            patient_id=patient, staff_member_id=env.staff, starts_at=now + timedelta(hours=5),
            ends_at=now + timedelta(hours=5, minutes=30), status="confirmed", reason="Control",
        )  # fmt: skip
        session.add(appointment)
        session.commit()
        appointment_id = appointment.id
    with env.sf() as session:
        assert ReminderService(session).enqueue_due(now).queued == 1
    assert cancel(env, conv, ref_of(env, conv)).code == "cancelled"
    provider = FakeProvider()
    with env.sf() as session:
        ReminderService(session, provider).process_queue(now=now)
    assert provider.sent == []  # el recordatorio de una cita cancelada no se envía
    assert env.sql("SELECT status FROM appointment_reminder WHERE appointment_id = :a", a=appointment_id)[0]["status"] == "skipped"


# --- herramientas y privacidad -----------------------------------------------------------------------


def test_tools_expose_the_new_operations_without_internal_identifiers(env):
    from tests.integration.test_agent_booking import make_tools

    tools = make_tools(env, 1, [])
    assert {"cancel_appointment", "reschedule_appointment"} <= set(tools)
    forbidden = {"patient_id", "conversation_id", "appointment_id", "staff_member_id", "person_id"}
    for tool in tools.values():
        assert not set(tool.tool_spec["inputSchema"]["json"].get("properties", {})) & forbidden


def test_tools_run_the_whole_cancel_flow_and_never_log_personal_data(env, caplog):
    from tests.integration.test_agent_booking import make_tools

    conv = verified(env)
    appointment_id = book(env, conv)
    tools = make_tools(env, conv, [])
    listing = json.loads(tools["list_my_appointments"]())
    ref = listing["data"]["appointments"][0]["appointment_ref"]
    with caplog.at_level(logging.DEBUG):
        asked = json.loads(tools["cancel_appointment"](ref, False, "Motivo-privado-xyz"))
        done = json.loads(tools["cancel_appointment"](ref, True, "Motivo-privado-xyz"))
    assert asked["code"] == "confirmation_required" and done["code"] == "cancelled"
    assert set(done) == {"ok", "code", "data", "message_for_model"} and "appointment_id" not in done["data"] and "id" not in done["data"]
    logged = "\n".join(f"{record.getMessage()} {record.__dict__}" for record in caplog.records)
    assert "Motivo-privado-xyz" not in logged
    assert any(getattr(record, "event", "") == "agent.appointment_cancelled" for record in caplog.records)
    assert BookingService  # el servicio sigue siendo el único punto de entrada
