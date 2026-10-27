import pytest
from sqlalchemy import text

from tests.integration.helpers import assert_error, make_patient, make_procedure, make_staff, ok
from tests.integration.test_appointments_api import schedule

APPOINTMENTS = "/api/v1/appointments"


@pytest.fixture
def appointment(client):
    """Cita de 120 minutos (10:00-12:00)."""
    staff_id = make_staff(client)
    schedule(client, staff_id)
    body = {"patient_id": make_patient(client), "staff_member_id": staff_id,
            "starts_at": "2026-11-02T10:00:00-05:00", "ends_at": "2026-11-02T12:00:00-05:00"}  # fmt: skip
    return ok(client.post(APPOINTMENTS, json=body), 201)["id"]


def url(appointment_id, detail_id=None):
    base = f"{APPOINTMENTS}/{appointment_id}/details"
    return base if detail_id is None else f"{base}/{detail_id}"


def update_procedure(session_factory, procedure_id, price=None, minutes=None):
    with session_factory() as session:
        if price is not None:
            session.execute(text("UPDATE procedure SET base_price=:v WHERE id=:id"), {"v": price, "id": procedure_id})
        if minutes is not None:
            session.execute(text("UPDATE procedure SET base_duration_minutes=:v WHERE id=:id"), {"v": minutes, "id": procedure_id})
        session.commit()


def test_create_detail_takes_price_and_duration_from_the_catalog(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_price="120.00", base_duration_minutes=30)
    result = ok(client.post(url(appointment), json={"procedure_id": procedure_id, "notes": "Molar"}), 201)
    assert (result["appointment_id"], result["procedure_id"], result["quantity"]) == (appointment, procedure_id, 1)
    assert result["unit_price"] == "120.00" and result["duration_minutes"] == 30
    assert result["line_amount"] == "120.00" and result["notes"] == "Molar"


def test_quantity_multiplies_the_duration_once_and_the_line_amount(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_price="120.00", base_duration_minutes=30)
    result = ok(client.post(url(appointment), json={"procedure_id": procedure_id, "quantity": 2}), 201)
    assert result["duration_minutes"] == 60  # total de la línea, no por unidad
    assert result["unit_price"] == "120.00" and result["line_amount"] == "240.00"


def test_unit_price_must_match_the_catalog_price_when_sent(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_price="120.00")
    assert ok(client.post(url(appointment), json={"procedure_id": procedure_id, "unit_price": "120.00"}), 201)
    assert ok(client.post(url(appointment), json={"procedure_id": procedure_id, "unit_price": "120"}), 201)
    assert_error(client.post(url(appointment), json={"procedure_id": procedure_id, "unit_price": "99.00"}), 422)


@pytest.mark.parametrize(
    "extra",
    [{"quantity": 0}, {"quantity": -1}, {"quantity": "x"}, {"quantity": 1.5}, {"quantity": None},
     {"unit_price": "-1.00"}, {"unit_price": "10.123"}, {"unit_price": "abc"}, {"unit_price": "99999999999"},
     {"duration_minutes": 10}, {"appointment_id": 2}, {"id": 1}, {"line_amount": "1.00"}],
)  # fmt: skip
def test_invalid_payloads(client, session_factory, appointment, extra):
    procedure_id = make_procedure(session_factory)
    assert_error(client.post(url(appointment), json={"procedure_id": procedure_id, **extra}), 422)


def test_missing_ids_and_inactive_procedure(client, session_factory, appointment):
    assert_error(client.post(url(appointment), json={"procedure_id": 999}), 422)
    assert_error(client.post(url(999), json={"procedure_id": make_procedure(session_factory)}), 404)
    assert_error(client.get(url(999)), 404)
    assert client.get(url(appointment, 1)).status_code == 405  # la spec no define GET de un detalle
    inactive = make_procedure(session_factory, is_active=False)
    assert_error(client.post(url(appointment), json={"procedure_id": inactive}), 409)
    assert_error(client.post(url(appointment), json={"procedure_id": 0}), 422)
    assert_error(client.post(url(appointment), json={}), 422)


def test_catalog_changes_do_not_alter_existing_details(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_price="100.00", base_duration_minutes=30)
    detail_id = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)["id"]
    update_procedure(session_factory, procedure_id, price="150.00", minutes=45)
    snapshot = next(d for d in ok(client.get(url(appointment))) if d["id"] == detail_id)
    assert (snapshot["unit_price"], snapshot["duration_minutes"]) == ("100.00", 30)
    new = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)
    assert (new["unit_price"], new["duration_minutes"]) == ("150.00", 45)


def test_changing_quantity_recalculates_the_duration_from_the_snapshot(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_price="100.00", base_duration_minutes=20)
    detail_id = ok(client.post(url(appointment), json={"procedure_id": procedure_id, "quantity": 2}), 201)["id"]  # 40
    update_procedure(session_factory, procedure_id, minutes=60)  # el catálogo cambia después
    three = ok(client.patch(url(appointment, detail_id), json={"quantity": 3}))
    assert (three["quantity"], three["duration_minutes"]) == (3, 60)  # 20 por unidad (snapshot) x 3
    assert three["line_amount"] == "300.00"
    one = ok(client.patch(url(appointment, detail_id), json={"quantity": 1}))
    assert one["duration_minutes"] == 20
    same = ok(client.patch(url(appointment, detail_id), json={"quantity": 1}))
    assert same["duration_minutes"] == 20  # repetir la misma cantidad no multiplica de nuevo


def test_patch_only_accepts_quantity_and_notes(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory)
    detail_id = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)["id"]
    assert ok(client.patch(url(appointment, detail_id), json={"notes": "x"}))["notes"] == "x"
    assert ok(client.patch(url(appointment, detail_id), json={"notes": None}))["notes"] is None
    for payload in ({}, {"quantity": 0}, {"quantity": None}, {"unit_price": "1.00"}, {"duration_minutes": 5},
                    {"procedure_id": 2}, {"appointment_id": 2}, {"id": 3}):
        assert_error(client.patch(url(appointment, detail_id), json=payload), 422)
    assert_error(client.patch(url(appointment, 999), json={"notes": "x"}), 404)


def test_total_duration_must_fit_inside_the_reserved_interval(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_duration_minutes=50)  # cita: 120 min
    first = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)["id"]  # 50
    ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)  # 100
    assert_error(client.post(url(appointment), json={"procedure_id": procedure_id}), 409)  # 150 > 120
    assert_error(client.patch(url(appointment, first), json={"quantity": 2}), 409)  # 50 -> 100 + 50 = 150
    assert len(ok(client.get(url(appointment)))) == 2  # nada quedó a medias
    exact = make_procedure(session_factory, base_duration_minutes=20)
    assert client.post(url(appointment), json={"procedure_id": exact}).status_code == 201  # 120 exactos


def test_rescheduling_cannot_shrink_below_the_details(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_duration_minutes=90)
    ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)
    shrink = {"ends_at": "2026-11-02T11:00:00-05:00"}  # 60 min < 90
    assert_error(client.patch(f"{APPOINTMENTS}/{appointment}", json=shrink), 409)
    assert client.patch(f"{APPOINTMENTS}/{appointment}", json={"ends_at": "2026-11-02T11:30:00-05:00"}).status_code == 200


def test_completed_and_cancelled_appointments_lock_their_details(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_duration_minutes=10)
    detail_id = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)["id"]
    client.patch(f"{APPOINTMENTS}/{appointment}/status", json={"status": "confirmed"})
    assert client.patch(url(appointment, detail_id), json={"notes": "ok"}).status_code == 200  # confirmada sí se edita
    client.patch(f"{APPOINTMENTS}/{appointment}/status", json={"status": "completed"})
    assert_error(client.post(url(appointment), json={"procedure_id": procedure_id}), 409)
    assert_error(client.patch(url(appointment, detail_id), json={"notes": "x"}), 409)
    assert_error(client.delete(url(appointment, detail_id)), 409)
    assert len(ok(client.get(url(appointment)))) == 1  # la consulta sigue disponible


def test_cancelled_appointment_also_locks_details(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_duration_minutes=10)
    detail_id = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)["id"]
    client.patch(f"{APPOINTMENTS}/{appointment}/status", json={"status": "cancelled"})
    assert_error(client.delete(url(appointment, detail_id)), 409)
    assert_error(client.patch(url(appointment, detail_id), json={"quantity": 1}), 409)


def test_delete_detail_keeps_appointment_and_procedure(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_duration_minutes=10)
    detail_id = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)["id"]
    assert ok(client.delete(url(appointment, detail_id)))["id"] == detail_id
    assert ok(client.get(url(appointment))) == []
    assert client.get(f"{APPOINTMENTS}/{appointment}").status_code == 200
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM procedure")).scalar() == 1
    assert_error(client.delete(url(appointment, detail_id)), 404)


def test_details_are_scoped_to_their_appointment(client, session_factory, appointment):
    procedure_id = make_procedure(session_factory, base_duration_minutes=10)
    detail_id = ok(client.post(url(appointment), json={"procedure_id": procedure_id}), 201)["id"]
    staff_id = make_staff(client)
    schedule(client, staff_id)
    other = ok(client.post(APPOINTMENTS, json={"patient_id": make_patient(client), "staff_member_id": staff_id,
        "starts_at": "2026-11-02T10:00:00-05:00", "ends_at": "2026-11-02T11:00:00-05:00"}), 201)["id"]  # fmt: skip
    assert_error(client.patch(url(other, detail_id), json={"notes": "x"}), 404)
    assert_error(client.delete(url(other, detail_id)), 404)
    assert ok(client.get(url(other))) == []


def test_creating_an_appointment_does_not_require_details(client, appointment):
    assert ok(client.get(url(appointment))) == []
