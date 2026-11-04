"""Servicio único de disponibilidad: precedencia de la spec 16 e intersección con la clínica (spec 22)."""

from datetime import datetime

import pytest

from app.modules.availability.availability_service import (
    AvailabilityService,
    Interval,
    interval_fits,
    merge_intervals,
    subtract_intervals,
)
from tests.integration.helpers import make_clinic, make_staff, ok, open_clinic, set_clinic_time_zone


def dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def iv(start: str, end: str) -> Interval:
    return Interval(dt(start), dt(end))


DAY = (dt("2026-11-02T00:00:00-05:00"), dt("2026-11-02T23:59:59-05:00"))  # lunes (Lima)


def add_schedule(client, staff_id, day=1, start="09:00", end="13:00", **extra):
    body = {"day_of_week": day, "starts_at": start, "ends_at": end, "valid_from": "2026-11-01", **extra}
    return ok(client.post(f"/api/v1/staff-members/{staff_id}/schedules", json=body), 201)["id"]


def add_exception(client, staff_id, start, end, kind="absence"):
    body = {"staff_member_id": staff_id, "exception_type": kind, "starts_at": start, "ends_at": end}
    return ok(client.post("/api/v1/schedule-exceptions", json=body), 201)["id"]


def add_override(client, staff_id, start, end, **extra):
    body = {"staff_member_id": staff_id, "starts_at": start, "ends_at": end, **extra}
    return ok(client.post("/api/v1/schedule-overrides", json=body), 201)["id"]


@pytest.fixture
def staff_id(client):
    return make_staff(client)


def intervals(session_factory, staff_id, window=DAY):
    with session_factory() as session:
        return AvailabilityService(session).staff_intervals(staff_id, *window)


# --- funciones puras ---------------------------------------------------------------------------


def test_merge_and_subtract_handle_partial_overlaps():
    merged = merge_intervals([iv("2026-11-02T09:00:00Z", "2026-11-02T11:00:00Z"), iv("2026-11-02T10:00:00Z", "2026-11-02T13:00:00Z"), iv("2026-11-02T13:00:00Z", "2026-11-02T14:00:00Z")])
    assert merged == [iv("2026-11-02T09:00:00Z", "2026-11-02T14:00:00Z")]
    cut = subtract_intervals(merged, [iv("2026-11-02T08:00:00Z", "2026-11-02T10:00:00Z"), iv("2026-11-02T12:00:00Z", "2026-11-02T12:30:00Z")])
    assert cut == [iv("2026-11-02T10:00:00Z", "2026-11-02T12:00:00Z"), iv("2026-11-02T12:30:00Z", "2026-11-02T14:00:00Z")]


def test_fits_requires_the_whole_duration_inside_one_interval():
    free = [iv("2026-11-02T10:00:00Z", "2026-11-02T12:00:00Z"), iv("2026-11-02T12:30:00Z", "2026-11-02T14:00:00Z")]
    assert interval_fits(free, dt("2026-11-02T10:00:00Z"), dt("2026-11-02T12:00:00Z"))
    assert not interval_fits(free, dt("2026-11-02T11:30:00Z"), dt("2026-11-02T13:00:00Z"))  # cruza un hueco


# --- horario semanal ---------------------------------------------------------------------------


def test_weekly_schedule_is_converted_with_the_application_time_zone(client, session_factory, staff_id):
    add_schedule(client, staff_id)
    assert intervals(session_factory, staff_id) == [iv("2026-11-02T14:00:00Z", "2026-11-02T18:00:00Z")]  # Lima = UTC-5
    tuesday = (dt("2026-11-03T00:00:00-05:00"), dt("2026-11-03T23:59:59-05:00"))
    assert intervals(session_factory, staff_id, tuesday) == []


def test_multiple_intervals_the_same_day(client, session_factory, staff_id):
    add_schedule(client, staff_id, start="09:00", end="13:00")
    add_schedule(client, staff_id, start="14:00", end="18:00")
    assert len(intervals(session_factory, staff_id)) == 2


def test_inactive_schedules_are_not_used(client, session_factory, staff_id):
    schedule_id = add_schedule(client, staff_id)
    client.patch(f"/api/v1/staff-members/{staff_id}/schedules/{schedule_id}/status", json={"is_active": False})
    assert intervals(session_factory, staff_id) == []


def test_validity_period_limits_the_pattern(client, session_factory, staff_id):
    add_schedule(client, staff_id, valid_from="2026-11-09", valid_until="2026-11-09")
    week = (dt("2026-11-02T00:00:00-05:00"), dt("2026-11-17T00:00:00-05:00"))
    assert intervals(session_factory, staff_id, week) == [iv("2026-11-09T14:00:00Z", "2026-11-09T18:00:00Z")]


def test_window_is_clipped(client, session_factory, staff_id):
    add_schedule(client, staff_id)
    window = (dt("2026-11-02T10:00:00-05:00"), dt("2026-11-02T11:00:00-05:00"))
    assert intervals(session_factory, staff_id, window) == [iv("2026-11-02T15:00:00Z", "2026-11-02T16:00:00Z")]


# --- overrides ---------------------------------------------------------------------------------


def test_override_adds_availability_outside_the_weekly_pattern(client, session_factory, staff_id):
    add_schedule(client, staff_id)
    add_override(client, staff_id, "2026-11-07T09:00:00-05:00", "2026-11-07T13:00:00-05:00")  # sábado
    saturday = (dt("2026-11-07T00:00:00-05:00"), dt("2026-11-07T23:59:59-05:00"))
    assert intervals(session_factory, staff_id, saturday) == [iv("2026-11-07T14:00:00Z", "2026-11-07T18:00:00Z")]


def test_override_merges_with_overlapping_weekly_interval(client, session_factory, staff_id):
    add_schedule(client, staff_id)  # 09-13
    add_override(client, staff_id, "2026-11-02T12:00:00-05:00", "2026-11-02T15:00:00-05:00")
    assert intervals(session_factory, staff_id) == [iv("2026-11-02T14:00:00Z", "2026-11-02T20:00:00Z")]


def test_inactive_override_has_no_effect(client, session_factory, staff_id):
    override_id = add_override(client, staff_id, "2026-11-02T09:00:00-05:00", "2026-11-02T10:00:00-05:00")
    client.patch(f"/api/v1/schedule-overrides/{override_id}/status", json={"is_active": False})
    assert intervals(session_factory, staff_id) == []
    add_override(client, staff_id, "2026-11-02T11:00:00-05:00", "2026-11-02T12:00:00-05:00", is_active=False)
    assert intervals(session_factory, staff_id) == []


# --- excepciones -------------------------------------------------------------------------------


def test_exception_blocks_only_the_overlapping_part(client, session_factory, staff_id):
    add_schedule(client, staff_id)
    add_exception(client, staff_id, "2026-11-02T10:00:00-05:00", "2026-11-02T11:00:00-05:00")
    assert intervals(session_factory, staff_id) == [
        iv("2026-11-02T14:00:00Z", "2026-11-02T15:00:00Z"),
        iv("2026-11-02T16:00:00Z", "2026-11-02T18:00:00Z"),
    ]


def test_exception_partially_overlapping_the_edges(client, session_factory, staff_id):
    add_schedule(client, staff_id)
    add_exception(client, staff_id, "2026-11-02T07:00:00-05:00", "2026-11-02T10:00:00-05:00")
    add_exception(client, staff_id, "2026-11-02T12:00:00-05:00", "2026-11-02T20:00:00-05:00")
    assert intervals(session_factory, staff_id) == [iv("2026-11-02T15:00:00Z", "2026-11-02T17:00:00Z")]


def test_exception_has_priority_over_an_override(client, session_factory, staff_id):
    add_override(client, staff_id, "2026-11-07T09:00:00-05:00", "2026-11-07T13:00:00-05:00")
    add_exception(client, staff_id, "2026-11-07T09:00:00-05:00", "2026-11-07T13:00:00-05:00", kind="closure")
    saturday = (dt("2026-11-07T00:00:00-05:00"), dt("2026-11-07T23:59:59-05:00"))
    assert intervals(session_factory, staff_id, saturday) == []


def test_exception_never_expands_availability(client, session_factory, staff_id):
    add_schedule(client, staff_id)
    before = intervals(session_factory, staff_id)
    add_exception(client, staff_id, "2026-11-02T00:00:00-05:00", "2026-11-02T08:00:00-05:00")  # fuera del horario
    add_exception(client, staff_id, "2026-11-02T19:00:00-05:00", "2026-11-02T23:00:00-05:00")
    assert intervals(session_factory, staff_id) == before


def test_exception_of_another_staff_member_is_ignored(client, session_factory, staff_id):
    other = make_staff(client)
    add_schedule(client, staff_id)
    add_exception(client, other, "2026-11-02T00:00:00-05:00", "2026-11-03T00:00:00-05:00")
    assert len(intervals(session_factory, staff_id)) == 1


# --- clínica -----------------------------------------------------------------------------------


def test_clinic_schedule_uses_the_clinic_time_zone(client, session_factory):
    clinic_id = make_clinic(client)
    body = {"day_of_week": 1, "starts_at": "09:00", "ends_at": "13:00", "valid_from": "2026-11-01"}
    ok(client.post(f"/api/v1/clinics/{clinic_id}/schedules", json=body), 201)
    with session_factory() as session:  # por defecto America/Lima (UTC-5)
        assert AvailabilityService(session).clinic_intervals(clinic_id, *DAY) == [iv("2026-11-02T14:00:00Z", "2026-11-02T18:00:00Z")]
    set_clinic_time_zone(session_factory, clinic_id, "Europe/Madrid")  # UTC+1 en noviembre
    window = (dt("2026-11-02T00:00:00+01:00"), dt("2026-11-02T23:59:59+01:00"))
    with session_factory() as session:
        assert AvailabilityService(session).clinic_intervals(clinic_id, *window) == [iv("2026-11-02T08:00:00Z", "2026-11-02T12:00:00Z")]


def test_clinic_exception_and_override_apply_to_the_clinic(client, session_factory):
    clinic_id = make_clinic(client)
    ok(client.post(f"/api/v1/clinics/{clinic_id}/schedules", json={"day_of_week": 1, "starts_at": "09:00", "ends_at": "13:00", "valid_from": "2026-11-01"}), 201)
    ok(client.post("/api/v1/schedule-exceptions", json={"clinic_id": clinic_id, "exception_type": "maintenance", "starts_at": "2026-11-02T10:00:00-05:00", "ends_at": "2026-11-02T11:00:00-05:00"}), 201)
    ok(client.post("/api/v1/schedule-overrides", json={"clinic_id": clinic_id, "starts_at": "2026-11-02T18:00:00-05:00", "ends_at": "2026-11-02T20:00:00-05:00"}), 201)
    with session_factory() as session:
        result = AvailabilityService(session).clinic_intervals(clinic_id, *DAY)
    assert result == [
        iv("2026-11-02T14:00:00Z", "2026-11-02T15:00:00Z"),
        iv("2026-11-02T16:00:00Z", "2026-11-02T18:00:00Z"),
        iv("2026-11-02T23:00:00Z", "2026-11-03T01:00:00Z"),
    ]


def test_staff_intervals_alone_ignore_the_clinic_but_effective_ones_do_not(client, session_factory, staff_id):
    clinic_id = open_clinic(client)
    ok(client.post("/api/v1/schedule-exceptions", json={"clinic_id": clinic_id, "exception_type": "closure", "starts_at": "2026-11-02T00:00:00-05:00", "ends_at": "2026-11-03T00:00:00-05:00"}), 201)
    add_schedule(client, staff_id)
    assert len(intervals(session_factory, staff_id)) == 1  # solo datos del personal
    with session_factory() as session:
        assert AvailabilityService(session).effective_staff_intervals(staff_id, *DAY) == []


def test_effective_intervals_intersect_clinic_and_staff(client, session_factory, staff_id):
    open_clinic(client)  # 09-13 y 14-18
    add_schedule(client, staff_id, start="09:00", end="17:00")
    with session_factory() as session:
        result = AvailabilityService(session).effective_staff_intervals(staff_id, *DAY)
    assert result == [iv("2026-11-02T14:00:00Z", "2026-11-02T18:00:00Z"), iv("2026-11-02T19:00:00Z", "2026-11-02T22:00:00Z")]
