import pytest

from tests.integration.helpers import (
    assert_error,
    make_patient,
    make_staff,
    ok,
    open_clinic,
    set_employment_status,
)

URL = "/api/v1/appointments"
# 2026-11-02 es lunes; América/Lima = UTC-5.
START = "2026-11-02T10:00:00-05:00"
END = "2026-11-02T10:45:00-05:00"


def schedule(client, staff_id, day=1, start="09:00", end="13:00"):
    open_clinic(client)  # la clínica debe estar abierta (spec 22)
    body = {"day_of_week": day, "starts_at": start, "ends_at": end, "valid_from": "2026-11-01"}
    return ok(client.post(f"/api/v1/staff-members/{staff_id}/schedules", json=body), 201)["id"]


def book(client, patient_id, staff_id, start=START, end=END, **extra):
    body = {"patient_id": patient_id, "staff_member_id": staff_id, "starts_at": start, "ends_at": end, **extra}
    return client.post(URL, json=body)


@pytest.fixture
def setup(client):
    staff_id = make_staff(client)
    schedule(client, staff_id)
    return {"patient": make_patient(client), "staff": staff_id}


def test_create_valid_appointment(client, setup):
    response = book(client, setup["patient"], setup["staff"], reason="Evaluación inicial")
    result = ok(response, 201)
    assert (result["patient_id"], result["staff_member_id"]) == (setup["patient"], setup["staff"])
    assert result["status"] == "pending" and result["reason"] == "Evaluación inicial"
    assert result["starts_at"].startswith("2026-11-02T15:00:00")  # instante en UTC
    assert result["created_at"] and result["updated_at"]


def test_missing_patient_or_staff(client, setup):
    assert_error(book(client, 999, setup["staff"]), 422)
    assert_error(book(client, setup["patient"], 999), 422)


def test_inactive_patient_person_or_staff_is_rejected(client, setup, session_factory):
    patient, staff = setup["patient"], setup["staff"]
    # Paciente inactivo.
    other_patient = make_patient(client)
    client.patch(f"/api/v1/patients/{other_patient}/status", json={"is_active": False})
    assert_error(book(client, other_patient, staff), 409)
    # Persona del paciente inactiva.
    person_id = client.get(f"/api/v1/patients/{patient}").json()["data"]["result"]["person_id"]
    client.patch(f"/api/v1/persons/{person_id}/status", json={"is_active": False})
    assert_error(book(client, patient, staff), 409)
    client.patch(f"/api/v1/persons/{person_id}/status", json={"is_active": True})
    # Personal inactivo, persona inactiva, terminado o de licencia.
    client.patch(f"/api/v1/staff/{staff}/status", json={"is_active": False})
    assert_error(book(client, patient, staff), 409)
    client.patch(f"/api/v1/staff/{staff}/status", json={"is_active": True})
    staff_person = client.get(f"/api/v1/staff/{staff}").json()["data"]["result"]["person_id"]
    client.patch(f"/api/v1/persons/{staff_person}/status", json={"is_active": False})
    assert_error(book(client, patient, staff), 409)
    client.patch(f"/api/v1/persons/{staff_person}/status", json={"is_active": True})
    for status in ("terminated", "on_leave"):
        set_employment_status(session_factory, staff, status)
        assert_error(book(client, patient, staff), 409)
    set_employment_status(session_factory, staff, "active")
    assert book(client, patient, staff).status_code == 201


@pytest.mark.parametrize(
    "overrides",
    [{"ends_at": START}, {"ends_at": "2026-11-02T09:00:00-05:00"},  # duración cero o negativa
     {"starts_at": "2026-11-02T10:00:00"}, {"ends_at": "2026-11-02T10:45:00"},  # sin zona horaria
     {"starts_at": "no-fecha"}, {"patient_id": 0}, {"staff_member_id": "x"},
     {"id": 1}, {"status": "confirmed"}, {"created_at": "2026-01-01T00:00:00Z"}, {"updated_at": "x"}],
)  # fmt: skip
def test_invalid_payloads(client, setup, overrides):
    body = {"patient_id": setup["patient"], "staff_member_id": setup["staff"], "starts_at": START, "ends_at": END, **overrides}
    assert_error(client.post(URL, json=body), 422)


def test_outside_availability_is_rejected(client, setup):
    p, s = setup["patient"], setup["staff"]
    assert_error(book(client, p, s, "2026-11-02T08:30:00-05:00", "2026-11-02T09:30:00-05:00"), 409)  # antes
    assert_error(book(client, p, s, "2026-11-02T12:30:00-05:00", "2026-11-02T13:30:00-05:00"), 409)  # se pasa
    assert_error(book(client, p, s, "2026-11-03T10:00:00-05:00", "2026-11-03T10:45:00-05:00"), 409)  # martes
    assert_error(book(client, p, make_staff(client)), 409)  # sin horarios
    assert book(client, p, s, "2026-11-02T12:15:00-05:00", "2026-11-02T13:00:00-05:00").status_code == 201


def test_availability_uses_the_time_zone_so_equivalent_instants_behave_the_same(client, setup):
    p, s = setup["patient"], setup["staff"]
    # 10:00-05:00 es lo mismo que 15:00Z; 09:30Z sería las 04:30 en Lima (fuera de horario).
    assert book(client, p, s, "2026-11-02T15:00:00Z", "2026-11-02T15:45:00Z").status_code == 201
    assert_error(book(client, p, s, "2026-11-02T09:30:00Z", "2026-11-02T10:15:00Z"), 409)


def test_exceptions_and_overrides_are_part_of_the_availability(client, setup):
    p, s = setup["patient"], setup["staff"]
    ok(client.post("/api/v1/schedule-exceptions", json={"staff_member_id": s, "exception_type": "absence", "starts_at": "2026-11-02T10:00:00-05:00", "ends_at": "2026-11-02T11:00:00-05:00"}), 201)
    assert_error(book(client, p, s, "2026-11-02T10:30:00-05:00", "2026-11-02T11:15:00-05:00"), 409)  # solape parcial
    assert book(client, p, s, "2026-11-02T11:00:00-05:00", "2026-11-02T11:45:00-05:00").status_code == 201
    ok(client.post("/api/v1/schedule-overrides", json={"staff_member_id": s, "starts_at": "2026-11-07T09:00:00-05:00", "ends_at": "2026-11-07T12:00:00-05:00"}), 201)
    assert book(client, p, s, "2026-11-07T10:00:00-05:00", "2026-11-07T10:45:00-05:00").status_code == 201


def test_a_clinic_exception_blocks_appointments(client, setup):
    p, s = setup["patient"], setup["staff"]
    clinic_id = open_clinic(client)
    ok(client.post("/api/v1/schedule-exceptions", json={"clinic_id": clinic_id, "exception_type": "closure", "starts_at": "2026-11-02T10:00:00-05:00", "ends_at": "2026-11-02T11:00:00-05:00"}), 201)
    assert_error(book(client, p, s), 409)  # coincide
    assert_error(book(client, p, s, "2026-11-02T10:30:00-05:00", "2026-11-02T11:15:00-05:00"), 409)  # parcial
    assert book(client, p, s, "2026-11-02T11:00:00-05:00", "2026-11-02T11:45:00-05:00").status_code == 201


def test_clinic_closed_or_lunch_break_rejects(client):
    open_clinic(client)
    p, s = make_patient(client), make_staff(client)
    for day in (1, 7):
        schedule(client, s, day=day, start="09:00", end="18:00")  # el personal cubre todo el día
    assert_error(book(client, p, s, "2026-11-02T12:30:00-05:00", "2026-11-02T13:30:00-05:00"), 409)  # cruza el almuerzo
    assert_error(book(client, p, s, "2026-11-02T13:00:00-05:00", "2026-11-02T14:00:00-05:00"), 409)  # almuerzo
    assert_error(book(client, p, s, "2026-11-02T17:30:00-05:00", "2026-11-02T18:30:00-05:00"), 409)  # pasa el cierre
    assert_error(book(client, p, s, "2026-11-02T08:30:00-05:00", "2026-11-02T09:30:00-05:00"), 409)  # antes de abrir
    assert_error(book(client, p, s, "2026-11-08T10:00:00-05:00", "2026-11-08T11:00:00-05:00"), 409)  # domingo cerrado
    assert_error(book(client, p, s, "2026-11-02T13:30:00-05:00", "2026-11-02T14:30:00-05:00"), 409)  # cruza 13-14
    assert book(client, p, s, "2026-11-02T14:00:00-05:00", "2026-11-02T15:00:00-05:00").status_code == 201


def test_staff_schedule_cannot_enable_a_closed_clinic(client):
    p = make_patient(client)
    s = make_staff(client)
    open_clinic(client, shifts=(("09:00", "13:00"),))
    schedule(client, s, start="09:00", end="18:00")
    assert book(client, p, s, "2026-11-02T10:00:00-05:00", "2026-11-02T11:00:00-05:00").status_code == 201
    assert_error(book(client, p, s, "2026-11-02T15:00:00-05:00", "2026-11-02T16:00:00-05:00"), 409)


def _sunday_opening(client):
    """Clínica cerrada los domingos con apertura extraordinaria 09:00-13:00 el 2026-11-08."""
    clinic_id = open_clinic(client)
    ok(client.post("/api/v1/schedule-overrides", json={"clinic_id": clinic_id, "starts_at": "2026-11-08T09:00:00-05:00", "ends_at": "2026-11-08T13:00:00-05:00"}), 201)


def test_clinic_override_does_not_enable_staff_without_own_availability(client):
    _sunday_opening(client)
    p, s = make_patient(client), make_staff(client)
    assert_error(book(client, p, s, "2026-11-08T10:00:00-05:00", "2026-11-08T11:00:00-05:00"), 409)


def test_clinic_override_with_regular_or_individual_availability(client):
    _sunday_opening(client)
    p = make_patient(client)
    regular, individual = make_staff(client), make_staff(client)
    schedule(client, regular, day=7, start="09:00", end="13:00")
    assert book(client, p, regular, "2026-11-08T10:00:00-05:00", "2026-11-08T11:00:00-05:00").status_code == 201
    ok(client.post("/api/v1/schedule-overrides", json={"staff_member_id": individual, "starts_at": "2026-11-08T09:00:00-05:00", "ends_at": "2026-11-08T13:00:00-05:00"}), 201)
    assert book(client, p, individual, "2026-11-08T10:00:00-05:00", "2026-11-08T11:00:00-05:00").status_code == 201


def test_individual_override_never_exceeds_the_clinic_opening(client):
    _sunday_opening(client)
    p, s = make_patient(client), make_staff(client)
    ok(client.post("/api/v1/schedule-overrides", json={"staff_member_id": s, "starts_at": "2026-11-08T09:00:00-05:00", "ends_at": "2026-11-08T16:00:00-05:00"}), 201)
    assert_error(book(client, p, s, "2026-11-08T12:00:00-05:00", "2026-11-08T14:00:00-05:00"), 409)
    assert book(client, p, s, "2026-11-08T12:00:00-05:00", "2026-11-08T13:00:00-05:00").status_code == 201


def test_reschedule_to_unavailable_time_is_rejected(client, setup):
    p, s = setup["patient"], setup["staff"]
    appointment_id = ok(book(client, p, s), 201)["id"]
    clinic_id = open_clinic(client)
    ok(client.post("/api/v1/schedule-exceptions", json={"clinic_id": clinic_id, "exception_type": "closure", "starts_at": "2026-11-02T11:00:00-05:00", "ends_at": "2026-11-02T12:00:00-05:00"}), 201)
    assert_error(client.patch(f"{URL}/{appointment_id}", json={"starts_at": "2026-11-02T11:15:00-05:00", "ends_at": "2026-11-02T11:45:00-05:00"}), 409)


def test_overlapping_appointments_of_the_same_staff_are_rejected(client, setup):
    p, s = setup["patient"], setup["staff"]
    ok(book(client, p, s), 201)
    for start, end in (("10:00", "10:45"), ("10:15", "10:30"), ("09:30", "10:15"), ("10:30", "11:15"), ("09:00", "12:00")):
        assert_error(book(client, p, s, f"2026-11-02T{start}:00-05:00", f"2026-11-02T{end}:00-05:00"), 409)
    # Adyacente y otro trabajador no chocan.
    assert book(client, p, s, "2026-11-02T10:45:00-05:00", "2026-11-02T11:30:00-05:00").status_code == 201
    other = make_staff(client)
    schedule(client, other)
    assert book(client, p, other).status_code == 201


def test_pending_and_confirmed_block_but_cancelled_and_completed_do_not(client, setup):
    p, s = setup["patient"], setup["staff"]
    appointment_id = ok(book(client, p, s), 201)["id"]
    assert_error(book(client, p, s), 409)  # pending bloquea
    client.patch(f"{URL}/{appointment_id}/status", json={"status": "confirmed"})
    assert_error(book(client, p, s), 409)  # confirmed bloquea
    client.patch(f"{URL}/{appointment_id}/status", json={"status": "completed"})
    second = ok(book(client, p, s), 201)["id"]  # completed no bloquea
    client.patch(f"{URL}/{second}/status", json={"status": "cancelled"})
    assert book(client, p, s).status_code == 201  # cancelled no bloquea


def test_get_and_not_found(client, setup):
    appointment_id = ok(book(client, setup["patient"], setup["staff"]), 201)["id"]
    assert ok(client.get(f"{URL}/{appointment_id}"))["id"] == appointment_id
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.get(f"{URL}/0"), 422)


# --- reprogramación ----------------------------------------------------------------------------


def test_reschedule_recalculates_availability_and_excludes_itself(client, setup):
    p, s = setup["patient"], setup["staff"]
    appointment_id = ok(book(client, p, s), 201)["id"]
    url = f"{URL}/{appointment_id}"
    # Mover dentro de su propio intervalo (solapa consigo misma) es válido.
    moved = ok(client.patch(url, json={"starts_at": "2026-11-02T10:15:00-05:00", "ends_at": "2026-11-02T11:00:00-05:00"}))
    assert moved["starts_at"].startswith("2026-11-02T15:15:00")
    assert_error(client.patch(url, json={"starts_at": "2026-11-02T12:30:00-05:00", "ends_at": "2026-11-02T13:30:00-05:00"}), 409)
    assert ok(client.get(url))["starts_at"].startswith("2026-11-02T15:15:00")  # no quedó a medias


def test_reschedule_cannot_overlap_another_appointment(client, setup):
    p, s = setup["patient"], setup["staff"]
    ok(book(client, p, s), 201)
    other = ok(book(client, p, s, "2026-11-02T11:00:00-05:00", "2026-11-02T11:45:00-05:00"), 201)["id"]
    assert_error(client.patch(f"{URL}/{other}", json={"starts_at": "2026-11-02T10:30:00-05:00"}), 409)


def test_reschedule_to_another_staff_member_validates_that_staff(client, setup, session_factory):
    p, s = setup["patient"], setup["staff"]
    appointment_id = ok(book(client, p, s), 201)["id"]
    url = f"{URL}/{appointment_id}"
    other = make_staff(client)
    assert_error(client.patch(url, json={"staff_member_id": other}), 409)  # sin horario
    schedule(client, other)
    assert ok(client.patch(url, json={"staff_member_id": other}))["staff_member_id"] == other
    set_employment_status(session_factory, s, "terminated")
    assert_error(client.patch(url, json={"staff_member_id": s}), 409)
    assert_error(client.patch(url, json={"staff_member_id": 999}), 422)


def test_edit_reason_only_and_invalid_updates(client, setup):
    appointment_id = ok(book(client, setup["patient"], setup["staff"]), 201)["id"]
    url = f"{URL}/{appointment_id}"
    assert ok(client.patch(url, json={"reason": "Control"}))["reason"] == "Control"
    assert ok(client.patch(url, json={"reason": None}))["reason"] is None
    assert_error(client.patch(url, json={"ends_at": "2026-11-02T09:00:00-05:00"}), 422)  # antes del inicio
    for payload in ({}, {"starts_at": None}, {"staff_member_id": None}, {"patient_id": 2}, {"status": "confirmed"}, {"id": 4}, {"starts_at": "2026-11-02T10:00:00"}):
        assert_error(client.patch(url, json=payload), 422)
    assert_error(client.patch(f"{URL}/999", json={"reason": "x"}), 404)


def test_completed_and_cancelled_appointments_cannot_be_edited(client, setup):
    p, s = setup["patient"], setup["staff"]
    cancelled = ok(book(client, p, s), 201)["id"]
    client.patch(f"{URL}/{cancelled}/status", json={"status": "cancelled"})
    assert_error(client.patch(f"{URL}/{cancelled}", json={"reason": "x"}), 409)
    completed = ok(book(client, p, s, "2026-11-02T11:00:00-05:00", "2026-11-02T11:45:00-05:00"), 201)["id"]
    client.patch(f"{URL}/{completed}/status", json={"status": "confirmed"})
    client.patch(f"{URL}/{completed}/status", json={"status": "completed"})
    assert_error(client.patch(f"{URL}/{completed}", json={"reason": "x"}), 409)


# --- estados -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "allowed"),
    [(["pending"], ["confirmed", "cancelled"]),
     (["pending", "confirmed"], ["completed", "cancelled"]),
     (["pending", "confirmed", "completed"], []),
     (["pending", "cancelled"], [])],
)  # fmt: skip
def test_status_transition_matrix(client, setup, path, allowed):
    p, s = setup["patient"], setup["staff"]
    appointment_id = ok(book(client, p, s), 201)["id"]
    url = f"{URL}/{appointment_id}/status"
    for step in path[1:]:
        assert client.patch(url, json={"status": step}).status_code == 200
    for target in ("pending", "confirmed", "completed", "cancelled"):
        status_before = ok(client.get(f"{URL}/{appointment_id}"))["status"]
        response = client.patch(url, json={"status": target})
        if target in allowed:
            assert response.status_code == 200
            break  # el estado cambió; las demás combinaciones se prueban en otras filas
        assert_error(response, 409)
        assert ok(client.get(f"{URL}/{appointment_id}"))["status"] == status_before


def test_cancelled_appointments_are_kept_and_cannot_be_reactivated(client, setup):
    p, s = setup["patient"], setup["staff"]
    appointment_id = ok(book(client, p, s), 201)["id"]
    client.patch(f"{URL}/{appointment_id}/status", json={"status": "cancelled"})
    assert ok(client.get(f"{URL}/{appointment_id}"))["status"] == "cancelled"
    assert_error(client.patch(f"{URL}/{appointment_id}/status", json={"status": "pending"}), 409)
    assert_error(client.patch(f"{URL}/{appointment_id}/status", json={"status": "confirmed"}), 409)
    assert client.delete(f"{URL}/{appointment_id}").status_code == 405  # no se borra físicamente
    assert ok(client.get(URL, params={"status": "cancelled"}))["total"] == 1


@pytest.mark.parametrize("status", ["done", "", None, 1])
def test_invalid_status_value(client, setup, status):
    appointment_id = ok(book(client, setup["patient"], setup["staff"]), 201)["id"]
    assert_error(client.patch(f"{URL}/{appointment_id}/status", json={"status": status}), 422)
    assert_error(client.patch(f"{URL}/999/status", json={"status": "confirmed"}), 404)


# --- listados ----------------------------------------------------------------------------------


def test_list_filters_and_sublists(client, setup):
    s, p1 = setup["staff"], setup["patient"]
    p2 = make_patient(client)
    other = make_staff(client)
    schedule(client, other)
    a = ok(book(client, p1, s, "2026-11-02T09:00:00-05:00", "2026-11-02T09:45:00-05:00"), 201)["id"]
    ok(book(client, p2, s, "2026-11-02T10:00:00-05:00", "2026-11-02T10:45:00-05:00"), 201)
    ok(book(client, p1, other, "2026-11-02T11:00:00-05:00", "2026-11-02T11:45:00-05:00"), 201)
    client.patch(f"{URL}/{a}/status", json={"status": "cancelled"})

    def total(url=URL, **params):
        return ok(client.get(url, params=params))["total"]

    assert total() == 3
    assert total(patient_id=p1) == 2 and total(staff_member_id=s) == 2
    assert total(status="cancelled") == 1 and total(status="pending") == 2
    assert total(starts_from="2026-11-02T10:00:00-05:00", starts_to="2026-11-02T11:00:00-05:00") == 1
    assert total(f"/api/v1/patients/{p1}/appointments") == 2
    assert total(f"/api/v1/staff-members/{s}/appointments") == 2
    assert total(f"/api/v1/patients/{p1}/appointments", status="pending") == 1
    assert [i["status"] for i in ok(client.get(URL, params={"sort_by": "starts_at", "order": "desc"}))["items"]] == ["pending", "pending", "cancelled"]
    assert len(ok(client.get(URL, params={"page": 2, "page_size": 2}))["items"]) == 1
    assert_error(client.get("/api/v1/patients/999/appointments"), 404)
    assert_error(client.get("/api/v1/staff-members/999/appointments"), 404)
    for params in ({"status": "done"}, {"sort_by": "reason"}, {"starts_from": "2026-11-02T10:00:00"}, {"page": 0}):
        assert_error(client.get(URL, params=params), 422)
