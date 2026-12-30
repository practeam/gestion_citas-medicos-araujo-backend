"""Agente de citas (spec 30): identificación, verificación, registro, horarios libres y agendamiento.

Se prueban los servicios y las herramientas con reglas en código, sin llamar a un modelo real. Un caso integra
Strands con un modelo falso para comprobar el cableado de las herramientas.
"""

import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from app.modules.agent.models.conversation_agent_context_model import ConversationAgentContext
from app.modules.agent.services.booking_service import BookingService
from app.modules.agent.services.patient_identification_service import (
    PatientIdentificationService,
    clean_name,
    normalize_dni,
    normalize_whatsapp,
)
from app.modules.agent.services.slot_token import SlotPayload, encode_slot
from app.modules.agent.tools.appointment_tools import ToolRuntime, build_appointment_tools
from app.modules.availability.slot_search_service import SlotSearchService
from tests.integration.fakes import contact, dumps, inbound_text, make_settings, sign, webhook_payload
from tests.integration.helpers import make_procedure, make_role, make_staff, ok, open_clinic

LIMA = ZoneInfo("America/Lima")
WA_ID = "51987654321"
DNI = "12345678"
BIRTH = "1990-05-17"
_n = {"i": 0}


def next_workday(days_ahead: int = 2) -> date:
    day = datetime.now(LIMA).date() + timedelta(days=days_ahead)
    while day.weekday() == 6:  # la clínica de las pruebas abre de lunes a sábado
        day += timedelta(days=1)
    return day


def settings(**overrides):
    values = {"agent_enabled": True, "agent_bookable_roles": "odontologo"}
    values.update(overrides)
    return make_settings(**values)


class Env:
    """Escenario: clínica abierta, un odontólogo con horario, y utilidades para hablar con los servicios."""

    def __init__(self, client, session_factory) -> None:
        self.client, self.sf = client, session_factory
        self.settings = settings()
        open_clinic(client, days=range(1, 7))
        self.role = make_role(client, "Odontologo")
        self.staff = self.new_staff()

    def new_staff(self) -> int:
        staff_id = make_staff(self.client)
        ok(self.client.post(f"/api/v1/staff-members/{staff_id}/roles", json={"role_id": self.role}), 201)
        for day in range(1, 7):
            for start, end in (("09:00", "13:00"), ("14:00", "18:00")):
                body = {"day_of_week": day, "starts_at": start, "ends_at": end, "valid_from": "2026-11-01"}
                ok(self.client.post(f"/api/v1/staff-members/{staff_id}/schedules", json=body), 201)
        return staff_id

    def conversation(self, sender: str = WA_ID, name: str = "Ana Torres") -> int:
        payload = webhook_payload(
            messages=[inbound_text(f"wamid.B{_n['i']}", "Hola", sender=sender)], contacts=[contact(wa_id=sender, name=name)]
        )
        _n["i"] += 1
        body = dumps(payload)
        self.client.post(
            "/api/v1/webhooks/whatsapp", content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sign(body)},
        )  # fmt: skip
        items = ok(self.client.get("/api/v1/conversations"))["items"]
        return max(item["id"] for item in items)

    def person(self, patient: bool = True, dni: str | None = DNI, birth: str | None = BIRTH, phone="+51987654321", **extra) -> int:
        body = {"first_name": "María Elena", "last_name": "Quispe", "phone_whatsapp": phone, **extra}
        if dni:
            body.update(document_type="DNI", document_number=dni)
        if birth:
            body["birth_date"] = birth
        person_id = ok(self.client.post("/api/v1/persons", json=body), 201)["id"]
        if patient:
            ok(self.client.post("/api/v1/patients", json={"person_id": person_id}), 201)
        return person_id

    def ids(self, conversation_id: int, **kwargs):
        with self.sf() as session:
            return PatientIdentificationService(session, self.settings)

    def run(self, fn):
        with self.sf() as session:
            return fn(PatientIdentificationService(session, self.settings), BookingService(session, self.settings))

    def identify(self, conv, dni=DNI):
        return self.run(lambda ident, _b: ident.identify(conv, dni))

    def verify(self, conv, birth):
        return self.run(lambda ident, _b: ident.verify_birth_date(conv, birth))

    def register(self, conv, **kwargs):
        args = {"first_name": "Lucía", "last_name": "Rojas", "is_self": True, **kwargs}
        return self.run(lambda ident, _b: ident.register(conv, **args))

    def slots(self, conv, day=None, **kwargs):
        day = day or next_workday()
        return self.run(lambda _i, book: book.find_slots(conv, day.isoformat(), **kwargs))

    def book(self, conv, slot_id, confirmed=True, reason="Dolor de muela"):
        return self.run(lambda _i, book: book.book(conv, slot_id, reason, confirmed))

    def appointments(self):
        return self.sql("SELECT * FROM appointment ORDER BY id")

    def context(self, conv):
        with self.sf() as session:
            return session.query(ConversationAgentContext).filter_by(conversation_id=conv).one()

    def sql(self, statement: str, **params):
        with self.sf() as session:
            result = session.execute(text(statement), params)
            rows = [dict(row._mapping) for row in result] if result.returns_rows else []
            session.commit()
            return rows


@pytest.fixture
def env(client, session_factory):
    return Env(client, session_factory)


# --- normalización ---------------------------------------------------------------------------------


@pytest.mark.parametrize("value,expected", [("12345678", "12345678"), (" 1234 5678 ", "12345678"), ("1234567", None), ("abc", None)])
def test_dni_normalization(value, expected):
    assert normalize_dni(value) == expected


@pytest.mark.parametrize(
    "value,expected", [("987654321", "+51987654321"), ("+51 987 654 321", "+51987654321"), ("123", None), ("", None), (None, None)]
)
def test_whatsapp_normalization(value, expected):
    assert normalize_whatsapp(value) == expected


@pytest.mark.parametrize("value,ok_", [("María  Elena", True), ("O'Brien-Pérez", True), ("", False), ("Ana123", False), ("x" * 101, False), ("<script>", False)])
def test_name_cleaning(value, ok_):
    assert (clean_name(value) is not None) is ok_


# --- identificación --------------------------------------------------------------------------------


def test_patient_with_the_same_whatsapp_is_verified_and_the_conversation_is_relinked(env):
    person_id = env.person()
    conv = env.conversation()
    result = env.identify(conv)
    assert result.code == "verified" and result.data == {"first_name": "María"}  # solo el primer nombre
    context = env.context(conv)
    assert context.identity_status == "verified" and context.patient_id is not None
    assert env.sql("SELECT person_id FROM conversation WHERE id = :id", id=conv)[0]["person_id"] == person_id


def test_a_different_number_requires_the_birth_date_and_nothing_is_disclosed(env):
    env.person(phone="+51911000111")
    conv = env.conversation()
    result = env.identify(conv)
    assert result.code == "needs_birth_date" and "María" not in result.to_json() and "Quispe" not in result.to_json()
    assert env.context(conv).identity_status == "pending_verification"
    assert env.context(conv).patient_id is None  # sin verificar no hay paciente activo
    assert env.sql("SELECT person_id FROM conversation WHERE id = :id", id=conv)[0]["person_id"] != env.sql("SELECT id FROM person WHERE document_number = :d", d=DNI)[0]["id"]


def test_the_correct_birth_date_verifies_and_wrong_ones_lock_after_three_attempts(env):
    env.person(phone="+51911000111")
    conv = env.conversation()
    env.identify(conv)
    first = env.verify(conv, "1991-01-01")
    assert first.code == "mismatch" and first.data["attempts_left"] == 2
    assert "1990" not in first.to_json()  # nunca se revela ni se insinúa la fecha
    assert env.verify(conv, "1991-01-02").code == "mismatch"
    assert env.verify(conv, "1991-01-03").code == "verification_locked"
    assert env.identify(conv).code == "verification_locked"  # no se puede reintentar en esta conversación
    assert env.context(conv).verification_locked is True


def test_correct_birth_date_after_a_failure_verifies(env):
    env.person(phone="+51911000111")
    conv = env.conversation()
    env.identify(conv)
    env.verify(conv, "1991-01-01")
    result = env.verify(conv, BIRTH)
    assert result.code == "verified" and env.context(conv).identity_status == "verified"


def test_invalid_birth_date_does_not_count_as_an_attempt(env):
    env.person(phone="+51911000111")
    conv = env.conversation()
    env.identify(conv)
    assert env.verify(conv, "17/05/1990").code == "invalid_date"
    assert env.context(conv).verification_attempts == 0


def test_a_patient_without_birth_date_and_another_number_cannot_be_verified(env):
    env.person(phone="+51911000111", birth=None)
    conv = env.conversation()
    assert env.identify(conv).code == "cannot_verify"
    assert env.context(conv).patient_id is None


def test_verify_without_a_pending_identification_is_rejected(env):
    conv = env.conversation()
    assert env.verify(conv, BIRTH).code == "no_pending_verification"


def test_unknown_invalid_and_inactive_documents(env, client):
    conv = env.conversation()
    assert env.identify(conv, "99999999").code == "not_found"
    assert env.identify(conv, "123").code == "invalid_document"
    person_id = env.person(phone="+51987654321")
    patient_id = ok(client.get("/api/v1/patients"))["items"][0]["id"]
    ok(client.patch(f"/api/v1/patients/{patient_id}/status", json={"is_active": False}))
    assert env.identify(conv).code == "patient_inactive"
    assert person_id


def test_a_person_without_patient_becomes_a_patient_once_verified(env):
    env.person(patient=False)
    conv = env.conversation()
    assert env.identify(conv).code == "verified"
    assert env.sql("SELECT COUNT(*) AS n FROM patient")[0]["n"] == 1


def test_a_bsuid_contact_is_never_treated_as_a_matching_phone_number(env):
    env.person(phone="+51911000111")
    conv = env.conversation()
    env.sql("UPDATE conversation SET external_contact_id = 'PE.13491208655302741918' WHERE id = :id", id=conv)
    assert env.identify(conv).code == "needs_birth_date"


# --- registro --------------------------------------------------------------------------------------


def test_self_registration_completes_the_provisional_person_without_duplicates(env):
    conv = env.conversation()
    persons_before = env.sql("SELECT COUNT(*) AS n FROM person")[0]["n"]
    result = env.register(conv, first_name="lucía", last_name="ROJAS", maternal_last_name="Díaz", document_number="87654321")
    assert result.code == "registered" and result.data["first_name"] == "Lucía"
    assert env.sql("SELECT COUNT(*) AS n FROM person")[0]["n"] == persons_before
    person = env.sql("SELECT * FROM person WHERE document_number = '87654321'")[0]
    assert (person["first_name"], person["last_name"], person["maternal_last_name"]) == ("Lucía", "Rojas", "Díaz")
    assert person["phone_whatsapp"] == "+" + WA_ID  # conserva el número del contacto
    assert env.context(conv).identity_status == "verified"


def test_registering_a_third_party_creates_a_new_person_with_its_own_whatsapp(env):
    conv = env.conversation()
    result = env.register(conv, first_name="Juan", last_name="Pérez", is_self=False, whatsapp="987111222")
    assert result.code == "registered" and result.data["has_whatsapp"] is True
    person = env.sql("SELECT * FROM person WHERE first_name = 'Juan'")[0]
    assert person["phone_whatsapp"] == "+51987111222"
    assert env.sql("SELECT first_name FROM person WHERE id = (SELECT person_id FROM conversation WHERE id = :c)", c=conv)[0]["first_name"] != "Juan"


def test_a_third_party_can_be_registered_without_whatsapp(env):
    conv = env.conversation()
    result = env.register(conv, first_name="Juan", last_name="Pérez", is_self=False)
    assert result.code == "registered" and result.data["has_whatsapp"] is False


def test_registration_rejects_a_document_already_in_use_and_invalid_data(env):
    env.person()
    conv = env.conversation(sender="51922333444")
    before = env.sql("SELECT COUNT(*) AS n FROM person")[0]["n"]
    assert env.register(conv, document_number=DNI).code == "document_in_use"
    assert env.register(conv, first_name="Ana123").code == "invalid_name"
    assert env.register(conv, document_number="12").code == "invalid_document"
    assert env.register(conv, is_self=False, whatsapp="12").code == "invalid_whatsapp"
    assert env.sql("SELECT COUNT(*) AS n FROM person")[0]["n"] == before


def test_repeating_the_same_registration_does_not_duplicate(env):
    conv = env.conversation()
    env.register(conv)
    before = (env.sql("SELECT COUNT(*) AS n FROM person")[0]["n"], env.sql("SELECT COUNT(*) AS n FROM patient")[0]["n"])
    assert env.register(conv).code == "registered"
    assert (env.sql("SELECT COUNT(*) AS n FROM person")[0]["n"], env.sql("SELECT COUNT(*) AS n FROM patient")[0]["n"]) == before


def test_self_registration_is_refused_when_the_contact_person_is_a_known_one(env):
    env.person(phone="+" + WA_ID, patient=False, dni=None)  # persona real con ese número, sin ser paciente
    conv = env.conversation(name="Otra")
    person_id = env.sql("SELECT person_id FROM conversation WHERE id = :c", c=conv)[0]["person_id"]
    env.sql("UPDATE person SET last_name = 'Real' WHERE id = :p", p=person_id)
    assert env.register(conv).code == "person_exists"


# --- horarios libres -------------------------------------------------------------------------------


def verified(env, conv=None):
    env.person()
    conv = conv or env.conversation()
    assert env.identify(conv).code == "verified"
    return conv


def test_slots_are_real_local_and_limited_to_five(env):
    conv = verified(env)
    result = env.slots(conv)
    options = result.data["slots"]
    assert result.ok and 1 <= len(options) <= 5
    for option in options:
        assert option["date"] == next_workday().isoformat() and option["weekday"]
        hour = int(option["time"][:2])
        assert 9 <= hour < 18 and hour != 13  # horario de la clínica; no hay hueco en el almuerzo
    assert len({option["slot_id"] for option in options}) == len(options)


def test_slots_respect_existing_appointments_and_exclude_cancelled_ones(env, client):
    conv = verified(env)
    day = next_workday()
    patient = ok(client.get("/api/v1/patients"))["items"][0]["id"]
    body = {
        "patient_id": patient, "staff_member_id": env.staff, "reason": "x",
        "starts_at": datetime.combine(day, datetime.min.time().replace(hour=10), LIMA).isoformat(),
        "ends_at": datetime.combine(day, datetime.min.time().replace(hour=10, minute=30), LIMA).isoformat(),
    }  # fmt: skip
    appointment = ok(client.post("/api/v1/appointments", json=body), 201)
    start = datetime.combine(day, datetime.min.time().replace(hour=9), LIMA)
    ten = datetime.combine(day, datetime.min.time().replace(hour=10), LIMA)

    def offered():
        with env.sf() as session:
            found = SlotSearchService(session, "America/Lima").find_free_slots([env.staff], start, start + timedelta(hours=4), 30, 30)
        return {slot.starts_at for slot in found}

    assert ten.astimezone(timezone.utc) not in offered() and len(offered()) == 7
    ok(client.patch(f"/api/v1/appointments/{appointment['id']}/status", json={"status": "cancelled"}))
    assert ten.astimezone(timezone.utc) in offered()
    assert conv


def test_slot_duration_follows_the_chosen_procedures(env):
    conv = verified(env)
    procedure = make_procedure(env.sf, base_duration_minutes=90)
    result = env.slots(conv, procedure_ids=[procedure])
    assert result.data["duration_minutes"] == 90 and result.data["procedures"]


def test_nobody_is_bookable_until_roles_or_specialties_are_configured(env):
    conv = verified(env)
    env.settings = settings(agent_bookable_roles="")
    assert env.slots(conv).code == "no_slots"
    env.settings = settings(agent_bookable_roles="Rol inexistente")
    assert env.slots(conv).code == "no_slots"


def test_dates_ranges_and_parts_of_the_day_are_validated(env):
    conv = verified(env)
    assert env.slots(conv, part_of_day="madrugada").code == "invalid_part_of_day"
    assert env.run(lambda _i, b: b.find_slots(conv, "mañana")).code == "invalid_date"
    assert env.run(lambda _i, b: b.find_slots(conv, "2026-12-10", "2026-12-01")).code == "invalid_date"
    assert env.run(lambda _i, b: b.find_slots(conv, "2026-12-10", "2027-03-10")).code == "range_too_large"
    assert env.slots(conv, day=date.today() - timedelta(days=3)).code == "date_out_of_range"
    assert env.slots(conv, day=date.today() + timedelta(days=400)).code == "date_out_of_range"
    assert env.slots(conv, part_of_day="evening").code == "no_slots"  # la clínica cierra a las 18:00


def test_part_of_day_filters_by_local_hour(env):
    conv = verified(env)
    afternoon = env.slots(conv, part_of_day="afternoon").data["slots"]
    morning = env.slots(conv, part_of_day="morning").data["slots"]
    assert afternoon and all(12 <= int(s["time"][:2]) < 18 for s in afternoon) and all(int(s["time"][:2]) < 12 for s in morning)


def test_one_option_per_time_even_with_several_professionals(env):
    conv = verified(env)
    env.new_staff()
    options = env.slots(conv).data["slots"]
    assert len({option["time"] for option in options}) == len(options)


def test_unknown_or_inactive_procedures_are_rejected(env):
    conv = verified(env)
    assert env.slots(conv, procedure_ids=[999]).code == "invalid_procedure"
    inactive = make_procedure(env.sf, is_active=False)
    assert env.slots(conv, procedure_ids=[inactive]).code == "invalid_procedure"


def test_procedure_catalog_hides_prices_unless_configured(env):
    make_procedure(env.sf, name="Limpieza dental", base_price="80.00")
    with env.sf() as session:
        assert "price" not in BookingService(session, env.settings).list_procedures("Limpieza").data["procedures"][0]
    env.settings = settings(agent_show_prices=True)
    with env.sf() as session:
        assert BookingService(session, env.settings).list_procedures("Limpieza").data["procedures"][0]["price"] == "80.00"
        assert BookingService(session, env.settings).list_procedures("zzz").code == "no_results"


# --- agendamiento ----------------------------------------------------------------------------------


def first_slot(env, conv, **kwargs):
    return env.slots(conv, **kwargs).data["slots"][0]["slot_id"]


def test_booking_creates_a_pending_appointment_with_its_details(env):
    conv = verified(env)
    procedure = make_procedure(env.sf, base_duration_minutes=60, base_price="120.00")
    result = env.book(conv, first_slot(env, conv, procedure_ids=[procedure]))
    assert result.code == "booked" and result.data["status"] == "pendiente de confirmación"
    appointment = env.appointments()[0]
    assert appointment["status"] == "pending" and appointment["reason"] == "Dolor de muela"
    assert env.sql("SELECT COUNT(*) AS n FROM appointment_detail WHERE appointment_id = :a", a=appointment["id"])[0]["n"] == 1
    assert env.context(conv).bookings_today == 1


def test_booking_without_explicit_confirmation_creates_nothing(env):
    conv = verified(env)
    result = env.book(conv, first_slot(env, conv), confirmed=False)
    assert result.code == "confirmation_required" and "weekday" in result.data and env.appointments() == []


def test_booking_needs_a_verified_patient(env):
    conv = env.conversation()
    slot = first_slot(env, conv)  # buscar horarios sin paciente está permitido
    assert env.book(conv, slot).code == "patient_required"
    env.person(phone="+51911000111")
    env.identify(conv)  # pendiente de verificación: tampoco basta
    assert env.book(conv, slot).code == "patient_required"
    assert env.appointments() == []


def test_a_slot_issued_without_patient_can_be_used_after_identification(env):
    conv = env.conversation()
    slot = first_slot(env, conv)
    env.person()
    env.identify(conv)
    assert env.book(conv, slot).code == "booked"


def test_forged_foreign_and_expired_slots_are_rejected(env):
    conv = verified(env)
    valid = first_slot(env, conv)
    other = env.conversation(sender="51922333444")
    assert env.book(conv, "inventado").code == "slot_invalid"
    assert env.book(conv, valid[:-3] + "AAA").code == "slot_invalid"  # firma alterada
    assert env.book(other, valid).code == "patient_required"  # otra conversación, sin paciente
    env.register(other, first_name="Otra", last_name="Persona")
    assert env.book(other, valid).code == "slot_invalid"  # el token pertenece a otra conversación
    now = datetime.now(timezone.utc)
    start = now + timedelta(days=3)
    expired = encode_slot(
        env.settings.jwt_secret_key,
        SlotPayload(conv, env.context(conv).patient_id, env.staff, start, start + timedelta(minutes=30), (), now - timedelta(minutes=1)),
    )
    assert env.book(conv, expired).code == "slot_expired"
    assert env.appointments() == []


def test_a_slot_for_another_patient_is_rejected(env):
    conv = verified(env)
    token = encode_slot(
        env.settings.jwt_secret_key,
        SlotPayload(conv, 9999, env.staff, datetime.now(timezone.utc) + timedelta(days=3), datetime.now(timezone.utc) + timedelta(days=3, minutes=30), (), datetime.now(timezone.utc) + timedelta(minutes=5)),
    )
    assert env.book(conv, token).code == "slot_invalid"


def test_a_signed_slot_outside_availability_is_still_rejected_by_the_appointment_rules(env):
    conv = verified(env)
    start = datetime.combine(next_workday(5), datetime.min.time().replace(hour=22), LIMA)  # fuera de horario
    token = encode_slot(
        env.settings.jwt_secret_key,
        SlotPayload(conv, env.context(conv).patient_id, env.staff, start, start + timedelta(minutes=30), (), datetime.now(timezone.utc) + timedelta(minutes=5)),
    )
    assert env.book(conv, token).code == "slot_taken"
    assert env.appointments() == []


def test_two_people_choosing_the_same_slot_do_not_double_book(env):
    first = verified(env)
    slot = first_slot(env, first)
    env.person(dni="87654321", phone="+51922333444")
    second = env.conversation(sender="51922333444", name="Luis")
    env.identify(second, "87654321")
    assert env.book(first, slot).code == "booked"
    # el segundo obtiene el mismo horario antes de que el primero reserve: se simula con un token propio
    token = encode_slot(
        env.settings.jwt_secret_key,
        SlotPayload(second, env.context(second).patient_id, env.staff, datetime.fromisoformat(env.appointments()[0]["starts_at"]).replace(tzinfo=timezone.utc) if isinstance(env.appointments()[0]["starts_at"], str) else env.appointments()[0]["starts_at"], datetime.now(timezone.utc) + timedelta(days=30), (), datetime.now(timezone.utc) + timedelta(minutes=5)),
    )
    assert env.book(second, token).code in {"slot_taken", "booking_failed"}
    assert len(env.appointments()) == 1


def test_business_limits_active_appointments_same_day_and_daily_bookings(env):
    env.settings = settings(agent_max_active_appointments=2, agent_max_bookings_per_day=5)
    conv = verified(env)
    assert env.book(conv, first_slot(env, conv)).code == "booked"
    # mismo día: no
    assert env.book(conv, first_slot(env, conv)).code == "duplicate_appointment"
    assert env.book(conv, first_slot(env, conv, day=next_workday(4))).code == "booked"
    # tope de citas próximas
    assert env.book(conv, first_slot(env, conv, day=next_workday(6))).code == "active_limit"
    assert len(env.appointments()) == 2


def test_daily_booking_limit_per_conversation(env):
    env.settings = settings(agent_max_bookings_per_day=1, agent_max_active_appointments=5)
    conv = verified(env)
    assert env.book(conv, first_slot(env, conv)).code == "booked"
    assert env.book(conv, first_slot(env, conv, day=next_workday(4))).code == "daily_limit"


def test_minimum_lead_time_and_horizon_apply_to_signed_slots(env):
    conv = verified(env)
    soon = datetime.now(timezone.utc) + timedelta(minutes=10)
    far = datetime.now(timezone.utc) + timedelta(days=200)

    def token(start):
        return encode_slot(
            env.settings.jwt_secret_key,
            SlotPayload(conv, env.context(conv).patient_id, env.staff, start, start + timedelta(minutes=30), (), datetime.now(timezone.utc) + timedelta(minutes=5)),
        )

    assert env.book(conv, token(soon)).code == "too_soon"
    assert env.book(conv, token(far)).code == "too_far"


def test_a_failing_detail_cancels_the_appointment_instead_of_leaving_it_half_done(env, monkeypatch):
    from app.modules.appointments.appointment_detail_exceptions import DetailProcedureInactiveError
    from app.modules.appointments.services.appointment_detail_service import AppointmentDetailService

    conv = verified(env)
    procedure = make_procedure(env.sf)
    slot = first_slot(env, conv, procedure_ids=[procedure])

    def boom(*_args, **_kwargs):
        raise DetailProcedureInactiveError()

    monkeypatch.setattr(AppointmentDetailService, "create", boom)
    assert env.book(conv, slot).code == "booking_failed"
    assert [a["status"] for a in env.appointments()] == ["cancelled"]  # no bloquea la agenda
    assert env.context(conv).bookings_today == 0


def test_reasons_are_sanitized(env):
    conv = verified(env)
    env.book(conv, first_slot(env, conv), reason="Dolor\n\x00fuerte   " + "x" * 600)
    reason = env.appointments()[0]["reason"]
    assert "\n" not in reason and "\x00" not in reason and len(reason) <= 500


def test_listing_appointments_needs_a_verified_patient_and_translates_statuses(env):
    conv = env.conversation()
    assert env.run(lambda _i, b: b.list_appointments(conv)).code == "patient_required"
    verified(env, conv)
    assert env.run(lambda _i, b: b.list_appointments(conv)).code == "none"
    env.book(conv, first_slot(env, conv))
    listed = env.run(lambda _i, b: b.list_appointments(conv)).data["appointments"]
    assert listed[0]["status"] == "pendiente de confirmación" and "patient_id" not in listed[0]


def test_clinic_info(env):
    with env.sf() as session:
        info = BookingService(session, env.settings).clinic_info()
    assert info.ok and info.data["address"] == "Av. 1"


# --- herramientas ----------------------------------------------------------------------------------


def make_tools(env, conv, handoffs):
    runtime = ToolRuntime(conv, env.sf, env.settings, handoffs.append)
    return {tool.tool_name: tool for tool in build_appointment_tools(runtime)}


def test_tools_never_expose_patient_or_conversation_identifiers_to_the_model(env):
    tools = make_tools(env, 1, [])
    assert set(tools) == {
        "get_clinic_info", "list_procedures", "identify_patient", "verify_patient_birth_date",
        "register_patient", "find_available_slots", "book_appointment", "list_my_appointments",
        "cancel_appointment", "reschedule_appointment",
    }  # fmt: skip
    forbidden = {"patient_id", "conversation_id", "person_id", "staff_member_id"}
    for tool in tools.values():
        properties = set(tool.tool_spec["inputSchema"]["json"].get("properties", {}))
        assert not properties & forbidden, tool.tool_name


def test_tool_results_are_uniform_json_without_internal_details(env, monkeypatch):
    import json

    conv = env.conversation()
    tools = make_tools(env, conv, [])
    parsed = json.loads(tools["identify_patient"]("99999999"))
    assert set(parsed) == {"ok", "code", "data", "message_for_model"} and parsed["code"] == "not_found"

    def explode(*_a, **_k):
        raise RuntimeError("fallo con datos internos: postgres://usuario:clave@host")

    monkeypatch.setattr(BookingService, "list_procedures", explode)
    result = json.loads(tools["list_procedures"](""))
    assert result["code"] == "internal_error" and "postgres" not in json.dumps(result)


def test_locking_the_verification_hands_off_to_staff_from_the_code(env):
    env.person(phone="+51911000111")
    conv = env.conversation()
    handoffs: list[str] = []
    tools = make_tools(env, conv, handoffs)
    tools["identify_patient"](DNI)
    for wrong in ("1991-01-01", "1991-01-02", "1991-01-03"):
        tools["verify_patient_birth_date"](wrong)
    assert handoffs and set(handoffs) == {"identity_unverified"}


def test_a_patient_without_birth_date_is_handed_off_by_the_code(env):
    env.person(phone="+51911000111", birth=None)
    conv = env.conversation()
    handoffs: list[str] = []
    make_tools(env, conv, handoffs)["identify_patient"](DNI)
    assert handoffs == ["identity_unverified"]


def test_personal_data_typed_by_the_user_is_never_logged(env, caplog):
    env.person(phone="+51911000111")
    conv = env.conversation()
    tools = make_tools(env, conv, [])
    with caplog.at_level(logging.DEBUG):
        tools["identify_patient"](DNI)
        tools["verify_patient_birth_date"](BIRTH)
        tools["register_patient"]("Lucía", "Rojas", False, whatsapp="987111222")
    logged = "\n".join(f"{record.getMessage()} {record.__dict__}" for record in caplog.records)
    assert DNI not in logged and BIRTH not in logged and "987111222" not in logged and "Lucía" not in logged
    assert any(getattr(record, "event", "") == "agent.tool_called" for record in caplog.records)


# --- integración con Strands (modelo falso) ----------------------------------------------------------


def test_the_strands_agent_runs_the_booking_tools_end_to_end(env):
    from app.modules.agent.runtime.context_builder import AgentInput, ChatTurn
    from tests.unit.test_agent_runtime import _fake_model

    env.person()
    conv = env.conversation()
    model = _fake_model(
        [("tool", "identify_patient", {"document_number": DNI}), ("text", "Hola María, ¿para qué día quieres tu cita?")]
    )
    from app.modules.agent.runtime.conversation_agent import StrandsConversationAgent

    def tools_for(data, request_handoff):
        return build_appointment_tools(ToolRuntime(data.conversation_id, env.sf, env.settings, request_handoff))

    agent = StrandsConversationAgent(env.settings, model=model, extra_tools=tools_for)
    result = agent.run(AgentInput(history=[ChatTurn("user", "Hola")], user_text=DNI, conversation_id=conv), "sistema")
    assert result.reply_text.startswith("Hola María") and result.handoff is False
    assert env.context(conv).identity_status == "verified"
    # el modelo recibió el resultado de la herramienta en su segundo turno: solo el primer nombre, nada más
    tool_result = model.seen[1][-1]["content"][0]["toolResult"]["content"][0]["text"]
    assert '"verified"' in tool_result and "Quispe" not in tool_result and DNI not in tool_result


# --- origen de la cita (spec 32) ----------------------------------------------------------------------


def test_whatsapp_appointments_are_pending_marked_and_filterable(env):
    env.person()
    conv = env.conversation()
    env.identify(conv)
    slot = env.slots(conv).data["slots"][0]
    assert env.book(conv, slot["slot_id"]).code == "booked"
    (booked,) = env.appointments()
    assert (booked["status"], booked["source"]) == ("pending", "whatsapp")

    starts = datetime.combine(next_workday(5), datetime.min.time(), tzinfo=LIMA) + timedelta(hours=10)
    body = {
        "patient_id": booked["patient_id"], "staff_member_id": env.staff,
        "starts_at": starts.isoformat(), "ends_at": (starts + timedelta(minutes=30)).isoformat(),
    }  # fmt: skip
    manual = ok(env.client.post("/api/v1/appointments", json=body), 201)
    assert manual["source"] == "staff"
    assert env.client.post("/api/v1/appointments", json={**body, "source": "whatsapp"}).status_code == 422  # no lo fija el cliente

    pending = ok(env.client.get("/api/v1/appointments?status=pending&source=whatsapp"))
    assert [item["id"] for item in pending["items"]] == [booked["id"]] and pending["total"] == 1
    assert env.client.get("/api/v1/appointments?source=otro").status_code == 422

    confirmed = ok(env.client.patch(f"/api/v1/appointments/{booked['id']}/status", json={"status": "confirmed"}))
    assert (confirmed["status"], confirmed["source"]) == ("confirmed", "whatsapp")  # conserva su origen
    assert ok(env.client.get("/api/v1/appointments?status=pending&source=whatsapp"))["total"] == 0
