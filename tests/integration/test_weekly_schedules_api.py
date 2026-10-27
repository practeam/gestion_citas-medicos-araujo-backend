"""Specs 13 (clinic_schedule) y 14 (staff_schedule): mismas reglas, dueño distinto."""

import pytest
from sqlalchemy import text

from tests.integration.helpers import assert_error, make_clinic, make_staff, ok


@pytest.fixture(params=["clinic", "staff"])
def owner(request, client):
    if request.param == "clinic":
        owner_id = make_clinic(client)
        return {"id": owner_id, "base": f"/api/v1/clinics/{owner_id}/schedules", "field": "clinic_id",
                "missing": "/api/v1/clinics/999/schedules", "table": "clinic_schedule"}  # fmt: skip
    owner_id = make_staff(client)
    return {"id": owner_id, "base": f"/api/v1/staff-members/{owner_id}/schedules", "field": "staff_member_id",
            "missing": "/api/v1/staff-members/999/schedules", "table": "staff_schedule"}  # fmt: skip


def body(**overrides):
    return {"day_of_week": 1, "starts_at": "09:00", "ends_at": "13:00", "valid_from": "2026-11-01",
            "valid_until": None, **overrides}  # fmt: skip


def test_create_and_get(client, owner):
    result = ok(client.post(owner["base"], json=body()), 201)
    assert result[owner["field"]] == owner["id"]
    assert (result["day_of_week"], result["starts_at"], result["ends_at"]) == (1, "09:00:00", "13:00:00")
    assert result["valid_from"] == "2026-11-01" and result["valid_until"] is None
    assert result["is_active"] is True
    assert result["created_at"] and result["updated_at"]
    assert ok(client.get(f"{owner['base']}/{result['id']}"))["id"] == result["id"]


def test_missing_owner_and_schedule(client, owner):
    assert_error(client.post(owner["missing"], json=body()), 404)
    assert_error(client.get(owner["missing"]), 404)
    assert_error(client.get(f"{owner['base']}/999"), 404)
    assert_error(client.patch(f"{owner['base']}/999", json={"day_of_week": 2}), 404)
    assert_error(client.patch(f"{owner['base']}/999/status", json={"is_active": False}), 404)


def test_schedule_is_scoped_to_its_owner(client, owner):
    schedule_id = ok(client.post(owner["base"], json=body()), 201)["id"]
    other = make_clinic(client) if owner["field"] == "clinic_id" else make_staff(client)
    prefix = "clinics" if owner["field"] == "clinic_id" else "staff-members"
    assert_error(client.get(f"/api/v1/{prefix}/{other}/schedules/{schedule_id}"), 404)


@pytest.mark.parametrize(
    "overrides",
    [{"day_of_week": 0}, {"day_of_week": 8}, {"day_of_week": "lunes"},
     {"starts_at": "13:00"}, {"starts_at": "14:00"},  # duración cero o negativa
     {"valid_until": "2026-10-31"},  # vigencia invertida
     {"starts_at": "25:00"}, {"valid_from": "no-fecha"}, {"valid_from": None}, {"is_active": False},
     {"id": 3}, {"created_at": "2026-01-01T00:00:00Z"}],
)  # fmt: skip
def test_invalid_payloads(client, owner, overrides):
    assert_error(client.post(owner["base"], json=body(**overrides)), 422)


def test_schedule_cannot_cross_midnight(client, owner):
    assert_error(client.post(owner["base"], json=body(starts_at="22:00", ends_at="02:00")), 422)
    assert client.post(owner["base"], json=body(starts_at="22:00", ends_at="23:59")).status_code == 201


def test_valid_until_equal_to_valid_from_is_allowed(client, owner):
    assert client.post(owner["base"], json=body(valid_until="2026-11-01")).status_code == 201


def test_two_non_overlapping_intervals_the_same_day(client, owner):
    assert client.post(owner["base"], json=body(starts_at="09:00", ends_at="13:00")).status_code == 201
    assert client.post(owner["base"], json=body(starts_at="14:00", ends_at="18:00")).status_code == 201
    # Tramos contiguos tampoco se solapan.
    assert client.post(owner["base"], json=body(starts_at="13:00", ends_at="14:00")).status_code == 201


@pytest.mark.parametrize(
    ("starts", "ends"), [("09:00", "13:00"), ("10:00", "11:00"), ("08:00", "09:30"), ("12:00", "15:00"), ("08:00", "14:00")]
)
def test_overlapping_intervals_with_same_validity_are_rejected(client, owner, starts, ends):
    client.post(owner["base"], json=body())
    assert_error(client.post(owner["base"], json=body(starts_at=starts, ends_at=ends)), 409)


def test_overlap_depends_on_day_and_validity_period(client, owner):
    client.post(owner["base"], json=body(valid_from="2026-11-01", valid_until="2026-11-30"))
    # Otro día: sin conflicto.
    assert client.post(owner["base"], json=body(day_of_week=2)).status_code == 201
    # Vigencias que no se tocan: sin conflicto.
    assert client.post(owner["base"], json=body(valid_from="2026-12-01")).status_code == 201
    # Vigencia que se intersecta (por una sola fecha): conflicto.
    assert_error(client.post(owner["base"], json=body(valid_from="2026-11-30", valid_until="2026-12-15")), 409)
    # Vigencia abierta (sin fin) que cubre la existente: conflicto con la de noviembre.
    other_day = body(day_of_week=3)
    client.post(owner["base"], json=body(day_of_week=3, valid_from="2026-11-10", valid_until="2026-11-20"))
    assert_error(client.post(owner["base"], json=other_day), 409)


def test_different_owners_do_not_conflict(client, owner):
    client.post(owner["base"], json=body())
    other = make_clinic(client) if owner["field"] == "clinic_id" else make_staff(client)
    prefix = "clinics" if owner["field"] == "clinic_id" else "staff-members"
    assert client.post(f"/api/v1/{prefix}/{other}/schedules", json=body()).status_code == 201


def test_inactive_schedules_do_not_conflict_and_reactivation_is_checked(client, owner):
    first = ok(client.post(owner["base"], json=body()), 201)["id"]
    client.patch(f"{owner['base']}/{first}/status", json={"is_active": False})
    second = ok(client.post(owner["base"], json=body()), 201)["id"]  # no choca con el inactivo
    assert_error(client.patch(f"{owner['base']}/{first}/status", json={"is_active": True}), 409)
    client.patch(f"{owner['base']}/{second}/status", json={"is_active": False})
    assert ok(client.patch(f"{owner['base']}/{first}/status", json={"is_active": True}))["is_active"] is True


def test_partial_update_revalidates_against_current_values(client, owner):
    schedule_id = ok(client.post(owner["base"], json=body()), 201)["id"]
    url = f"{owner['base']}/{schedule_id}"
    assert ok(client.patch(url, json={"ends_at": "12:00"}))["ends_at"] == "12:00:00"
    assert_error(client.patch(url, json={"starts_at": "12:00"}), 422)  # starts == ends
    assert_error(client.patch(url, json={"valid_until": "2026-10-01"}), 422)
    assert ok(client.patch(url, json={"valid_until": "2026-12-31"}))["valid_until"] == "2026-12-31"
    assert ok(client.patch(url, json={"valid_until": None}))["valid_until"] is None


def test_update_cannot_create_an_overlap(client, owner):
    client.post(owner["base"], json=body(starts_at="09:00", ends_at="12:00"))
    other = ok(client.post(owner["base"], json=body(starts_at="14:00", ends_at="16:00")), 201)["id"]
    assert_error(client.patch(f"{owner['base']}/{other}", json={"starts_at": "11:00"}), 409)
    assert_error(client.patch(f"{owner['base']}/{other}", json={"day_of_week": 1, "starts_at": "10:00"}), 409)
    assert client.patch(f"{owner['base']}/{other}", json={"day_of_week": 2}).status_code == 200


def test_update_does_not_conflict_with_itself(client, owner):
    schedule_id = ok(client.post(owner["base"], json=body()), 201)["id"]
    assert client.patch(f"{owner['base']}/{schedule_id}", json={"starts_at": "10:00"}).status_code == 200


@pytest.mark.parametrize(
    "payload", [{}, {"day_of_week": None}, {"starts_at": None}, {"valid_from": None}, {"day_of_week": 9},
                {"id": 2}, {"is_active": False}, {"clinic_id": 2}, {"staff_member_id": 2}]
)  # fmt: skip
def test_update_rejects_invalid_payloads(client, owner, payload):
    schedule_id = ok(client.post(owner["base"], json=body()), 201)["id"]
    assert_error(client.patch(f"{owner['base']}/{schedule_id}", json=payload), 422)


def test_updated_at_changes_on_update(client, owner, session_factory):
    schedule_id = ok(client.post(owner["base"], json=body()), 201)["id"]
    with session_factory() as session:
        session.execute(text(f"UPDATE {owner['table']} SET created_at='2020-01-01 00:00:00', updated_at='2020-01-01 00:00:00'"))
        session.commit()
    result = ok(client.patch(f"{owner['base']}/{schedule_id}", json={"ends_at": "12:00"}))
    assert result["created_at"].startswith("2020-01-01")
    assert not result["updated_at"].startswith("2020-01-01")


def test_list_filters_and_pagination(client, owner):
    for day, start in ((2, "09:00"), (1, "14:00"), (1, "09:00")):
        client.post(owner["base"], json=body(day_of_week=day, starts_at=start, ends_at=f"{int(start[:2]) + 2}:00"))
    items = ok(client.get(owner["base"]))["items"]
    assert [(i["day_of_week"], i["starts_at"]) for i in items] == [(1, "09:00:00"), (1, "14:00:00"), (2, "09:00:00")]
    assert ok(client.get(owner["base"], params={"day_of_week": 1}))["total"] == 2
    client.patch(f"{owner['base']}/{items[0]['id']}/status", json={"is_active": False})
    assert ok(client.get(owner["base"], params={"is_active": False}))["total"] == 1
    assert len(ok(client.get(owner["base"], params={"page": 2, "page_size": 2}))["items"]) == 1
    assert_error(client.get(owner["base"], params={"day_of_week": 9}), 422)


def test_no_delete_endpoint_history_is_kept_by_deactivating(client, owner):
    schedule_id = ok(client.post(owner["base"], json=body()), 201)["id"]
    assert client.delete(f"{owner['base']}/{schedule_id}").status_code == 405
    client.patch(f"{owner['base']}/{schedule_id}/status", json={"is_active": False})
    assert ok(client.get(f"{owner['base']}/{schedule_id}"))["is_active"] is False


def test_status_requires_strict_boolean(client, owner):
    schedule_id = ok(client.post(owner["base"], json=body()), 201)["id"]
    for value in ("false", 1, None):
        assert_error(client.patch(f"{owner['base']}/{schedule_id}/status", json={"is_active": value}), 422)


def test_creating_owner_creates_no_schedules(client, session_factory):
    make_clinic(client)
    make_staff(client)
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM clinic_schedule")).scalar() == 0
        assert session.execute(text("SELECT COUNT(*) FROM staff_schedule")).scalar() == 0
