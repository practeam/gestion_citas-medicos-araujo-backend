"""Recordatorios de citas (spec 28): ventana, elegibilidad, cola persistente, envío, errores e idempotencia.

Usa un proveedor simulado y el doble de WhatsApp de las pruebas: nunca se envía un mensaje real.
La concurrencia se verifica con sesiones independientes sobre el mismo almacén (el reclamo del trabajo es una
actualización atómica); el comportamiento con varios procesos sobre PostgreSQL real no se simula aquí.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError

from app.modules.appointments.models.appointment_detail_model import AppointmentDetail
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.reminders.providers.notification_provider import NotificationError
from app.modules.reminders.providers.whatsapp_notification_provider import WhatsAppNotificationProvider
from app.modules.reminders.reminder_constants import MAX_ATTEMPTS, WINDOW
from app.modules.reminders.reminder_worker import next_run_at
from app.modules.reminders.repositories.reminder_repository import Candidate, ReminderRepository
from app.modules.reminders.services.reminder_service import ReminderService
from app.modules.whatsapp.whatsapp_exceptions import WhatsAppApiError
from tests.integration.fakes import dumps, make_settings, sign, status_event, webhook_payload
from tests.integration.helpers import make_patient, make_procedure, make_staff

NOW = datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)  # 07:00 en Lima
PHONE = "+51 987 654 321"
WA_ID = "51987654321"
WEBHOOK = "/api/v1/webhooks/whatsapp"


# --- utilidades ---------------------------------------------------------------------------------


class FakeProvider:
    """Proveedor de notificaciones simulado: registra lo enviado y permite programar resultados."""

    channel = "whatsapp"

    def __init__(self) -> None:
        self.sent = []
        self.outcomes: list = []  # una entrada por llamada: excepción o identificador; vacío = éxito
        self.configured = True

    @property
    def is_configured(self) -> bool:
        return self.configured

    def send_reminder(self, notification) -> str:
        self.sent.append(notification)
        outcome = self.outcomes.pop(0) if self.outcomes else f"wamid.rem.{len(self.sent)}"
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def staff_id(client) -> int:
    return make_staff(client)


def sql(session_factory, statement: str, **params):
    with session_factory() as session:
        result = session.execute(text(statement), params)
        session.commit()
        return result


def reminders(session_factory) -> list[dict]:
    with session_factory() as session:
        rows = session.execute(text("SELECT * FROM appointment_reminder ORDER BY id")).mappings().all()
        return [dict(row) for row in rows]


def make_case(client, session_factory, staff_id, hours=3.0, status="confirmed", whatsapp=PHONE, reason=None, **person):
    """Paciente con número de WhatsApp (`whatsapp`) y una cita que empieza en `NOW + hours`."""
    patient_id = make_patient(client, phone_whatsapp=whatsapp, **person) if whatsapp else make_patient(client, **person)
    starts_at = NOW + timedelta(hours=hours)
    with session_factory() as session:
        appointment = Appointment(
            patient_id=patient_id, staff_member_id=staff_id, starts_at=starts_at,
            ends_at=starts_at + timedelta(minutes=30), status=status, reason=reason,
        )  # fmt: skip
        session.add(appointment)
        session.commit()
        return patient_id, appointment.id


def run_enqueue(session_factory, now=NOW):
    with session_factory() as session:
        return ReminderService(session).enqueue_due(now)


def run_queue(session_factory, provider, now=NOW):
    with session_factory() as session:
        return ReminderService(session, provider).process_queue(now=now)


def statuses(session_factory) -> list[str]:
    return [row["status"] for row in reminders(session_factory)]


# --- ventana temporal ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (timedelta(hours=3), 1),  # dentro de la ventana
        (timedelta(0), 1),  # exactamente el límite inferior: se incluye
        (WINDOW - timedelta(minutes=1), 1),  # justo antes del límite superior
        (WINDOW, 0),  # exactamente el límite superior: no se incluye
        (timedelta(minutes=-1), 0),  # cita pasada
        (timedelta(hours=25), 0),  # fuera de la ventana
        (timedelta(days=-2), 0),
    ],
)
def test_time_window(client, session_factory, staff_id, offset, expected):
    make_case(client, session_factory, staff_id, hours=offset.total_seconds() / 3600)
    result = run_enqueue(session_factory)
    assert result.queued == expected
    assert len(reminders(session_factory)) == expected


def test_window_is_now_to_now_plus_24_hours(session_factory):
    result = run_enqueue(session_factory)
    assert (result.window_start, result.window_end) == (NOW, NOW + timedelta(hours=24))


def test_without_eligible_appointments_nothing_is_queued(session_factory):
    result = run_enqueue(session_factory)
    assert (result.candidates, result.queued) == (0, 0)
    assert reminders(session_factory) == []


def test_enqueue_registers_the_queue_entry(client, session_factory, staff_id):
    patient_id, appointment_id = make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    (row,) = reminders(session_factory)
    assert (row["appointment_id"], row["patient_id"]) == (appointment_id, patient_id)
    assert (row["reminder_type"], row["channel"], row["status"], row["attempt_count"]) == ("whatsapp_24h", "whatsapp", "queued", 0)
    assert row["queued_at"] is not None and row["sent_at"] is None and row["external_message_id"] is None


# --- pacientes y citas ----------------------------------------------------------------------------


@pytest.mark.parametrize(("status", "expected"), [("confirmed", 1), ("pending", 0), ("cancelled", 0), ("completed", 0)])
def test_only_confirmed_appointments(client, session_factory, staff_id, status, expected):
    make_case(client, session_factory, staff_id, status=status)
    assert run_enqueue(session_factory).queued == expected


def test_inactive_patient_is_excluded(client, session_factory, staff_id):
    patient_id, _ = make_case(client, session_factory, staff_id)
    sql(session_factory, "UPDATE patient SET is_active=0 WHERE id=:id", id=patient_id)
    assert run_enqueue(session_factory).queued == 0


def test_inactive_person_is_excluded(client, session_factory, staff_id):
    patient_id, _ = make_case(client, session_factory, staff_id)
    sql(session_factory, "UPDATE person SET is_active=0 WHERE id=(SELECT person_id FROM patient WHERE id=:id)", id=patient_id)
    assert run_enqueue(session_factory).queued == 0


def test_patient_without_consent_is_excluded(client, session_factory, staff_id):
    patient_id, _ = make_case(client, session_factory, staff_id)
    sql(session_factory, "UPDATE patient SET allows_reminders=0 WHERE id=:id", id=patient_id)
    assert run_enqueue(session_factory).queued == 0


@pytest.mark.parametrize("phone", [None, "123", "abc", "+" + "9" * 20])
def test_invalid_or_missing_whatsapp_phone_is_excluded(client, session_factory, staff_id, phone):
    patient_id, _ = make_case(client, session_factory, staff_id, whatsapp=None)
    sql(session_factory, "UPDATE person SET phone_whatsapp=:p WHERE id=(SELECT person_id FROM patient WHERE id=:id)", p=phone, id=patient_id)
    result = run_enqueue(session_factory)
    assert (result.queued, result.invalid_phone) == (0, 1)


def test_reminders_go_to_phone_whatsapp_not_to_phone(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id, whatsapp=PHONE, phone="+51 900 000 001")
    run_enqueue(session_factory)
    run_queue(session_factory, provider)
    assert provider.sent[0].recipient == WA_ID


def test_patient_with_only_phone_and_no_whatsapp_is_excluded(client, session_factory, staff_id):
    make_case(client, session_factory, staff_id, whatsapp=None, phone="+51 900 000 001")
    assert run_enqueue(session_factory).queued == 0


# --- contenido -----------------------------------------------------------------------------------


def _notification(client, session_factory, staff_id, provider, hours=3.0, **kwargs):
    make_case(client, session_factory, staff_id, hours=hours, **kwargs)
    run_enqueue(session_factory)
    run_queue(session_factory, provider)
    return provider.sent[0]


def test_content_uses_local_date_and_time_and_patient_name(client, session_factory, staff_id, provider):
    n = _notification(client, session_factory, staff_id, provider, first_name="María", last_name="Quispe")
    assert (n.patient_name, n.appointment_date, n.appointment_time) == ("María Quispe", "12/11/2026", "10:00")  # 15:00Z = 10:00 Lima
    assert n.recipient == WA_ID


def test_content_prefers_procedures_over_reason(client, session_factory, staff_id, provider):
    _, appointment_id = make_case(client, session_factory, staff_id, reason="Dolor")
    first = make_procedure(session_factory, name="Limpieza dental")
    second = make_procedure(session_factory, name="Ortodoncia")
    with session_factory() as session:
        for procedure_id in (first, second, first):
            session.add(AppointmentDetail(appointment_id=appointment_id, procedure_id=procedure_id, quantity=1, unit_price=Decimal("10"), duration_minutes=30))
        session.commit()
    run_enqueue(session_factory)
    run_queue(session_factory, provider)
    assert provider.sent[0].reason == "Limpieza dental, Ortodoncia"  # sin repetidos


def test_content_falls_back_to_reason_then_to_a_neutral_text(client, session_factory, staff_id, provider):
    n = _notification(client, session_factory, staff_id, provider, reason="Dolor de muela\n\n  superior")
    assert n.reason == "Dolor de muela superior"  # una sola línea
    provider2 = FakeProvider()
    n2 = _notification(client, session_factory, staff_id, provider2, hours=4.0, reason=None)
    assert n2.reason == "Atención odontológica"


# --- idempotencia ---------------------------------------------------------------------------------


def test_running_the_process_twice_does_not_duplicate(client, session_factory, staff_id):
    make_case(client, session_factory, staff_id)
    assert run_enqueue(session_factory).queued == 1
    second = run_enqueue(session_factory)
    assert (second.candidates, second.queued) == (0, 0)
    assert len(reminders(session_factory)) == 1


def test_a_concurrent_duplicate_is_absorbed_by_the_unique_constraint(client, session_factory, staff_id, monkeypatch):
    """Otro proceso creó el recordatorio después de que este leyó sus candidatos: la base lo rechaza."""
    make_case(client, session_factory, staff_id)
    with session_factory() as session:
        candidate = Candidate(*session.execute(text(
            "SELECT a.id, a.patient_id, p.phone_whatsapp FROM appointment a "
            "JOIN patient t ON t.id=a.patient_id JOIN person p ON p.id=t.person_id"
        )).first())  # fmt: skip
    run_enqueue(session_factory)
    monkeypatch.setattr(ReminderRepository, "find_candidates", lambda *args, **kwargs: [candidate])
    result = run_enqueue(session_factory)
    assert (result.queued, result.duplicates) == (0, 1)
    assert len(reminders(session_factory)) == 1


def test_database_rejects_a_second_reminder_of_the_same_type(client, session_factory, staff_id):
    patient_id, appointment_id = make_case(client, session_factory, staff_id)
    insert = (
        "INSERT INTO appointment_reminder (appointment_id, patient_id, reminder_type, channel, status, scheduled_at, attempt_count) "
        "VALUES (:a, :p, :t, 'whatsapp', 'queued', '2026-11-12 12:00:00', 0)"
    )
    sql(session_factory, insert, a=appointment_id, p=patient_id, t="whatsapp_24h")
    with pytest.raises(IntegrityError):
        sql(session_factory, insert, a=appointment_id, p=patient_id, t="whatsapp_24h")
    sql(session_factory, insert, a=appointment_id, p=patient_id, t="otro_tipo")  # otro tipo sí es posible


def test_database_rejects_an_unknown_status(client, session_factory, staff_id):
    patient_id, appointment_id = make_case(client, session_factory, staff_id)
    with pytest.raises(IntegrityError):
        sql(
            session_factory,
            "INSERT INTO appointment_reminder (appointment_id, patient_id, reminder_type, channel, status, scheduled_at, attempt_count) "
            "VALUES (:a, :p, 'whatsapp_24h', 'whatsapp', 'inventado', '2026-11-12 12:00:00', 0)",
            a=appointment_id, p=patient_id,
        )  # fmt: skip


def test_candidate_search_is_a_single_query(client, session_factory, staff_id):
    for hours in (1, 2, 3, 4, 5):
        make_case(client, session_factory, staff_id, hours=hours)
    engine = session_factory.kw["bind"]
    statements: list[str] = []
    event.listen(engine, "before_cursor_execute", lambda conn, cur, stmt, *a: statements.append(stmt))
    with session_factory() as session:
        assert len(ReminderRepository(session).find_candidates(NOW, NOW + WINDOW)) == 5
    assert len([s for s in statements if s.lstrip().upper().startswith("SELECT")]) == 1  # sin N+1


# --- envío y resultados -------------------------------------------------------------------------


def test_successful_send_registers_the_result(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    result = run_queue(session_factory, provider)
    assert (result.claimed, result.sent) == (1, 1)
    (row,) = reminders(session_factory)
    assert (row["status"], row["attempt_count"], row["external_message_id"]) == ("sent", 1, "wamid.rem.1")
    assert row["sent_at"] is not None and row["last_error"] is None and row["locked_at"] is None
    assert len(provider.sent) == 1


def test_a_sent_reminder_is_never_sent_again(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    run_queue(session_factory, provider)
    run_enqueue(session_factory)
    run_queue(session_factory, provider, now=NOW + timedelta(minutes=5))
    assert len(provider.sent) == 1


def test_permanent_error_fails_without_retrying(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    provider.outcomes = [NotificationError("meta_error_132001")]
    result = run_queue(session_factory, provider)
    assert result.failed == 1
    (row,) = reminders(session_factory)
    assert (row["status"], row["attempt_count"], row["last_error"]) == ("failed", 1, "meta_error_132001")
    run_queue(session_factory, provider, now=NOW + timedelta(days=1))
    assert len(provider.sent) == 1


def test_retryable_error_is_requeued_with_backoff(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    provider.outcomes = [NotificationError("connection_error", retryable=True)]
    assert run_queue(session_factory, provider).retried == 1
    (row,) = reminders(session_factory)
    assert (row["status"], row["attempt_count"], row["last_error"]) == ("queued", 1, "connection_error")
    assert row["next_attempt_at"] is not None

    assert run_queue(session_factory, provider, now=NOW + timedelta(seconds=30)).claimed == 0  # aún no vence
    assert len(provider.sent) == 1
    assert run_queue(session_factory, provider, now=NOW + timedelta(seconds=61)).sent == 1  # reintento exitoso
    (row,) = reminders(session_factory)
    assert (row["status"], row["attempt_count"]) == ("sent", 2)


def test_retries_stop_after_the_maximum_attempts(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    provider.outcomes = [NotificationError("rate_limited", retryable=True) for _ in range(MAX_ATTEMPTS)]
    now = NOW
    for _ in range(MAX_ATTEMPTS):
        run_queue(session_factory, provider, now=now)
        now += timedelta(minutes=10)
    (row,) = reminders(session_factory)
    assert (row["status"], row["attempt_count"], row["last_error"]) == ("failed", MAX_ATTEMPTS, "rate_limited")
    run_queue(session_factory, provider, now=now + timedelta(days=1))
    assert len(provider.sent) == MAX_ATTEMPTS


def test_unknown_outcome_is_uncertain_and_never_retried_blindly(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    provider.outcomes = [NotificationError("outcome_unknown", outcome_unknown=True)]
    assert run_queue(session_factory, provider).uncertain == 1
    (row,) = reminders(session_factory)
    assert (row["status"], row["last_error"], row["external_message_id"]) == ("uncertain", "outcome_unknown", None)
    run_queue(session_factory, provider, now=NOW + timedelta(days=1))
    assert len(provider.sent) == 1


def test_an_unexpected_provider_failure_is_uncertain(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    provider.outcomes = [RuntimeError("boom")]
    assert run_queue(session_factory, provider).uncertain == 1
    assert reminders(session_factory)[0]["last_error"] == "unexpected_error"


def test_one_failure_does_not_stop_the_others(client, session_factory, staff_id, provider):
    for hours in (1, 2, 3):
        make_case(client, session_factory, staff_id, hours=hours)
    run_enqueue(session_factory)
    provider.outcomes = [NotificationError("meta_error_131026"), "wamid.ok.1", RuntimeError("boom")]
    result = run_queue(session_factory, provider)
    assert (result.claimed, result.failed, result.sent, result.uncertain) == (3, 1, 1, 1)
    assert sorted(statuses(session_factory)) == ["failed", "sent", "uncertain"]


def test_provider_not_configured_leaves_the_queue_untouched(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    provider.configured = False
    assert run_queue(session_factory, provider).claimed == 0
    assert statuses(session_factory) == ["queued"]
    assert reminders(session_factory)[0]["attempt_count"] == 0


# --- validaciones en el worker --------------------------------------------------------------------


def _enqueued(client, session_factory, staff_id, **kwargs):
    patient_id, appointment_id = make_case(client, session_factory, staff_id, **kwargs)
    run_enqueue(session_factory)
    return patient_id, appointment_id


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("UPDATE appointment SET status='cancelled' WHERE id=:a", "appointment_not_confirmed"),
        ("UPDATE appointment SET status='completed' WHERE id=:a", "appointment_not_confirmed"),
        ("UPDATE patient SET is_active=0 WHERE id=:p", "patient_inactive"),
        ("UPDATE patient SET allows_reminders=0 WHERE id=:p", "no_consent"),
        ("UPDATE person SET phone_whatsapp=NULL WHERE id=(SELECT person_id FROM patient WHERE id=:p)", "invalid_phone"),
        ("UPDATE person SET phone_whatsapp='12' WHERE id=(SELECT person_id FROM patient WHERE id=:p)", "invalid_phone"),
        ("UPDATE appointment SET starts_at='2026-11-13 12:00:00', ends_at='2026-11-13 12:30:00' WHERE id=:a", "appointment_outside_window"),
    ],
)
def test_the_worker_revalidates_before_sending(client, session_factory, staff_id, provider, change, reason):
    patient_id, appointment_id = _enqueued(client, session_factory, staff_id)
    sql(session_factory, change, a=appointment_id, p=patient_id)
    result = run_queue(session_factory, provider)
    assert result.skipped == 1 and provider.sent == []
    (row,) = reminders(session_factory)
    assert (row["status"], row["last_error"]) == ("skipped", reason)


def test_the_worker_skips_an_appointment_that_already_passed(client, session_factory, staff_id, provider):
    _enqueued(client, session_factory, staff_id, hours=1)
    assert run_queue(session_factory, provider, now=NOW + timedelta(hours=2)).skipped == 1
    assert provider.sent == [] and reminders(session_factory)[0]["last_error"] == "appointment_past"


def test_the_worker_skips_a_reminder_that_already_has_an_external_id(client, session_factory, staff_id, provider):
    _enqueued(client, session_factory, staff_id)
    sql(session_factory, "UPDATE appointment_reminder SET external_message_id='wamid.previo'")
    run_queue(session_factory, provider)
    assert provider.sent == [] and reminders(session_factory)[0]["last_error"] == "already_sent"


# --- cola persistente y concurrencia ---------------------------------------------------------------


def test_jobs_survive_a_restart(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)  # el "proceso programado" termina; sus sesiones y servicios desaparecen
    assert statuses(session_factory) == ["queued"]
    assert run_queue(session_factory, provider).sent == 1  # otro worker (nuevo proceso) retoma el trabajo


def test_a_job_can_only_be_claimed_once(client, session_factory, staff_id):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    first, second = session_factory(), session_factory()
    try:
        assert ReminderRepository(first).claim(1, NOW) is True
        first.commit()
        assert ReminderRepository(second).claim(1, NOW) is False
        second.rollback()
    finally:
        first.close()
        second.close()
    (row,) = reminders(session_factory)
    assert (row["status"], row["attempt_count"]) == ("processing", 1)


def test_two_workers_do_not_send_the_same_reminder_twice(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    other = FakeProvider()
    run_queue(session_factory, provider)
    run_queue(session_factory, other)
    assert len(provider.sent) + len(other.sent) == 1


def test_processing_jobs_are_not_picked_up_by_another_worker(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    sql(session_factory, "UPDATE appointment_reminder SET status='processing', locked_at=:t, attempt_count=1", t=NOW.strftime("%Y-%m-%d %H:%M:%S"))
    assert run_queue(session_factory, provider, now=NOW + timedelta(minutes=1)).claimed == 0
    assert provider.sent == []


def test_an_interrupted_job_becomes_uncertain_instead_of_being_resent(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    sql(session_factory, "UPDATE appointment_reminder SET status='processing', locked_at=:t, attempt_count=1", t=NOW.strftime("%Y-%m-%d %H:%M:%S"))
    run_queue(session_factory, provider, now=NOW + timedelta(minutes=30))
    (row,) = reminders(session_factory)
    assert (row["status"], row["last_error"]) == ("uncertain", "worker_interrupted")
    assert provider.sent == []


# --- proveedor de WhatsApp ----------------------------------------------------------------------------


def _whatsapp_provider(whatsapp, **settings):
    return WhatsAppNotificationProvider(whatsapp, make_settings(**settings))


def test_test_mode_sends_hello_world_without_parameters(client, session_factory, staff_id, whatsapp):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    run_queue(session_factory, _whatsapp_provider(whatsapp, whatsapp_reminder_test_mode=True))
    (sent,) = whatsapp.sent
    assert (sent["name"], sent["language"], sent["components"]) == ("hello_world", "en_US", None)
    assert sent["recipient"].wa_id == WA_ID
    assert reminders(session_factory)[0]["external_message_id"].startswith("wamid.out")


def test_definitive_mode_sends_the_approved_template_with_four_parameters(client, session_factory, staff_id, whatsapp):
    make_case(client, session_factory, staff_id, first_name="Ana", last_name="Pérez", reason="Control")
    run_enqueue(session_factory)
    settings = {"whatsapp_reminder_test_mode": False, "whatsapp_reminder_template": "appointment_reminder", "whatsapp_reminder_language": "es"}
    run_queue(session_factory, _whatsapp_provider(whatsapp, **settings))
    (sent,) = whatsapp.sent
    assert (sent["name"], sent["language"]) == ("appointment_reminder", "es")
    (body,) = sent["components"]
    assert body["type"] == "body"
    assert [p["text"] for p in body["parameters"]] == ["Ana Pérez", "12/11/2026", "10:00", "Control"]


def test_the_provider_without_a_template_is_not_configured(whatsapp):
    assert _whatsapp_provider(whatsapp, whatsapp_reminder_test_mode=False, whatsapp_reminder_template="").is_configured is False
    assert _whatsapp_provider(whatsapp).is_configured is True
    whatsapp.configured = False
    assert _whatsapp_provider(whatsapp).is_configured is False


@pytest.mark.parametrize(
    ("meta_error", "expected"),
    [
        (WhatsAppApiError("rechazado", status=400, code=132001), ("meta_error_132001", False, False)),
        (WhatsAppApiError("no autorizado", status=401), ("meta_error_401", False, False)),
        (WhatsAppApiError("límite", status=429), ("rate_limited", True, False)),
        (WhatsAppApiError("sin conexión"), ("connection_error", True, False)),
        (WhatsAppApiError("timeout", outcome_unknown=True), ("outcome_unknown", False, True)),
        (WhatsAppApiError("caída de Meta", status=503, outcome_unknown=True), ("outcome_unknown", False, True)),
    ],
)
def test_meta_errors_are_classified(whatsapp, meta_error, expected):
    from app.modules.reminders.providers.notification_provider import ReminderNotification

    whatsapp.send_error = meta_error
    notification = ReminderNotification(WA_ID, "Ana", "12/11/2026", "10:00", "Control")
    with pytest.raises(NotificationError) as raised:
        _whatsapp_provider(whatsapp).send_reminder(notification)
    assert (raised.value.code, raised.value.retryable, raised.value.outcome_unknown) == expected


def test_meta_timeout_leaves_the_reminder_uncertain_end_to_end(client, session_factory, staff_id, whatsapp):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    whatsapp.send_error = WhatsAppApiError("WhatsApp no respondió a tiempo", outcome_unknown=True)
    provider = _whatsapp_provider(whatsapp)
    run_queue(session_factory, provider)
    run_queue(session_factory, provider, now=NOW + timedelta(days=1))
    assert statuses(session_factory) == ["uncertain"] and whatsapp.sent == []


# --- sent vs delivered ----------------------------------------------------------------------------------


def _webhook(client, status_events):
    body = dumps(webhook_payload(statuses=status_events, contacts=[]))
    return client.post(WEBHOOK, content=body, headers={"X-Hub-Signature-256": sign(body), "Content-Type": "application/json"})


def _sent_reminder(client, session_factory, staff_id, provider):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    run_queue(session_factory, provider)
    return reminders(session_factory)[0]["external_message_id"]


def test_delivery_confirmation_marks_the_reminder_delivered(client, session_factory, staff_id, provider):
    wamid = _sent_reminder(client, session_factory, staff_id, provider)
    assert statuses(session_factory) == ["sent"]  # aceptado por Meta, aún sin confirmación de entrega
    assert _webhook(client, [status_event(wamid, "delivered")]).status_code == 200
    assert statuses(session_factory) == ["delivered"]
    _webhook(client, [status_event(wamid, "sent")])  # un estado atrasado no degrada el actual
    assert statuses(session_factory) == ["delivered"]


def test_a_read_receipt_also_confirms_delivery(client, session_factory, staff_id, provider):
    wamid = _sent_reminder(client, session_factory, staff_id, provider)
    _webhook(client, [status_event(wamid, "read")])
    assert statuses(session_factory) == ["delivered"]


def test_a_delivery_failure_reported_by_meta_marks_the_reminder_failed(client, session_factory, staff_id, provider):
    wamid = _sent_reminder(client, session_factory, staff_id, provider)
    _webhook(client, [status_event(wamid, "failed", errors=[{"code": 131026, "title": "Undeliverable"}])])
    assert statuses(session_factory) == ["failed"] and reminders(session_factory)[0]["last_error"] == "delivery_failed"


def test_unrelated_statuses_still_behave_as_before(client, session_factory):
    assert _webhook(client, [status_event("wamid.desconocido", "delivered")]).status_code == 200
    assert reminders(session_factory) == []


# --- programación -------------------------------------------------------------------------------


LIMA = ZoneInfo("America/Lima")


@pytest.mark.parametrize(
    ("now_utc", "expected_utc"),
    [
        (datetime(2026, 11, 12, 11, 59, tzinfo=timezone.utc), datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)),  # 06:59 Lima → hoy 07:00
        (datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc), datetime(2026, 11, 12, 13, 0, tzinfo=timezone.utc)),  # 07:00 exactas → 08:00
        (datetime(2026, 11, 12, 20, 15, tzinfo=timezone.utc), datetime(2026, 11, 12, 21, 0, tzinfo=timezone.utc)),  # 15:15 Lima → 16:00
        (datetime(2026, 11, 13, 0, 59, tzinfo=timezone.utc), datetime(2026, 11, 13, 1, 0, tzinfo=timezone.utc)),  # 19:59 Lima → 20:00 (última)
        (datetime(2026, 11, 13, 1, 0, tzinfo=timezone.utc), datetime(2026, 11, 13, 12, 0, tzinfo=timezone.utc)),  # 20:00 Lima → mañana 07:00
        (datetime(2026, 11, 12, 3, 0, tzinfo=timezone.utc), datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)),  # 22:00 de ayer en Lima → hoy 07:00
    ],
)
def test_the_scheduler_runs_hourly_only_in_daytime_in_the_app_time_zone(now_utc, expected_utc):
    assert next_run_at(now_utc, LIMA) == expected_utc


def test_an_appointment_already_reminded_with_the_old_type_is_not_reminded_again(client, session_factory, staff_id):
    make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    sql(session_factory, "UPDATE appointment_reminder SET reminder_type='whatsapp_12h', status='sent'")
    assert run_enqueue(session_factory, now=NOW + timedelta(hours=1)).queued == 0


# --- contexto para el agente -----------------------------------------------------------------------------


def _recent(session_factory, patient_id, contact_id=WA_ID, now=NOW + timedelta(hours=1)):
    with session_factory() as session:
        person_id = session.execute(text("SELECT person_id FROM patient WHERE id=:id"), {"id": patient_id}).scalar_one()
        return ReminderService(session).recent_for_contact(person_id, contact_id, now)


def test_the_recent_reminder_is_available_in_local_time(client, session_factory, staff_id, provider):
    patient_id, _ = make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    assert _recent(session_factory, patient_id) is None  # en cola: aún no se envió
    run_queue(session_factory, provider)
    assert _recent(session_factory, patient_id).strftime("%d/%m/%Y %H:%M") == "12/11/2026 10:00"


def test_the_recent_reminder_is_hidden_when_it_does_not_apply(client, session_factory, staff_id, provider):
    patient_id, appointment_id = make_case(client, session_factory, staff_id)
    run_enqueue(session_factory)
    run_queue(session_factory, provider)
    assert _recent(session_factory, patient_id, contact_id="51900000000") is None  # escribe otro número
    assert _recent(session_factory, patient_id, contact_id=None) is None
    assert _recent(session_factory, patient_id, now=NOW + timedelta(hours=4)) is None  # la cita ya pasó
    sql(session_factory, "UPDATE appointment SET status='cancelled' WHERE id=:a", a=appointment_id)
    assert _recent(session_factory, patient_id) is None
