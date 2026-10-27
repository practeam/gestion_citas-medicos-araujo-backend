import pytest

from tests.integration.helpers import assert_error, make_clinic, make_staff, ok

URL = "/api/v1/schedule-overrides"


def body(**overrides):
    base = {"clinic_id": None, "staff_member_id": None, "starts_at": "2026-11-07T09:00:00-05:00",
            "ends_at": "2026-11-07T13:00:00-05:00", "reason": "Apertura extraordinaria", "is_active": True}  # fmt: skip
    return {**base, **overrides}


def test_create_clinic_override_with_the_spec_contract(client):
    clinic_id = make_clinic(client)
    result = ok(client.post(URL, json=body(clinic_id=clinic_id)), 201)
    assert (result["clinic_id"], result["staff_member_id"]) == (clinic_id, None)
    assert result["is_active"] is True and result["reason"] == "Apertura extraordinaria"
    assert result["starts_at"].startswith("2026-11-07T14:00:00")


def test_is_active_defaults_to_true_and_can_start_inactive(client):
    staff_id = make_staff(client)
    default = {k: v for k, v in body(staff_member_id=staff_id).items() if k != "is_active"}
    assert ok(client.post(URL, json=default), 201)["is_active"] is True
    assert ok(client.post(URL, json=body(staff_member_id=staff_id, is_active=False)), 201)["is_active"] is False


def test_exactly_one_target_and_it_must_exist(client):
    clinic_id, staff_id = make_clinic(client), make_staff(client)
    assert_error(client.post(URL, json=body()), 422)
    assert_error(client.post(URL, json=body(clinic_id=clinic_id, staff_member_id=staff_id)), 422)
    assert_error(client.post(URL, json=body(clinic_id=999)), 422)
    assert_error(client.post(URL, json=body(staff_member_id=999)), 422)


@pytest.mark.parametrize(
    "overrides",
    [{"ends_at": "2026-11-07T09:00:00-05:00"}, {"starts_at": "2026-11-07T14:00:00-05:00"},
     {"starts_at": "2026-11-07T09:00:00"}, {"is_active": "yes"}, {"is_active": None}, {"id": 1}],
)  # fmt: skip
def test_invalid_payloads(client, overrides):
    assert_error(client.post(URL, json=body(clinic_id=make_clinic(client), **overrides)), 422)


def test_overlapping_active_overrides_of_the_same_target_are_rejected(client):
    staff_id, other = make_staff(client), make_staff(client)
    ok(client.post(URL, json=body(staff_member_id=staff_id)), 201)
    for start, end in (("08:00", "10:00"), ("10:00", "11:00"), ("12:00", "15:00"), ("08:00", "14:00")):
        payload = body(staff_member_id=staff_id, starts_at=f"2026-11-07T{start}:00-05:00", ends_at=f"2026-11-07T{end}:00-05:00")
        assert_error(client.post(URL, json=payload), 409)
    # Contiguo (toca el borde), otro objetivo y otro tipo de objetivo no chocan.
    assert client.post(URL, json=body(staff_member_id=staff_id, starts_at="2026-11-07T13:00:00-05:00", ends_at="2026-11-07T14:00:00-05:00")).status_code == 201
    assert client.post(URL, json=body(staff_member_id=other)).status_code == 201
    assert client.post(URL, json=body(clinic_id=make_clinic(client))).status_code == 201


def test_inactive_overrides_do_not_conflict_and_reactivation_is_checked(client):
    staff_id = make_staff(client)
    first = ok(client.post(URL, json=body(staff_member_id=staff_id)), 201)["id"]
    client.patch(f"{URL}/{first}/status", json={"is_active": False})
    second = ok(client.post(URL, json=body(staff_member_id=staff_id)), 201)["id"]
    assert_error(client.patch(f"{URL}/{first}/status", json={"is_active": True}), 409)
    client.patch(f"{URL}/{second}/status", json={"is_active": False})
    assert ok(client.patch(f"{URL}/{first}/status", json={"is_active": True}))["is_active"] is True
    assert client.post(URL, json=body(staff_member_id=staff_id, is_active=False)).status_code == 201


def test_get_and_not_found(client):
    override_id = ok(client.post(URL, json=body(clinic_id=make_clinic(client))), 201)["id"]
    assert ok(client.get(f"{URL}/{override_id}"))["id"] == override_id
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.patch(f"{URL}/999", json={"reason": "x"}), 404)
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)


def test_patch_interval_reason_and_target_is_immutable(client):
    staff_id = make_staff(client)
    override_id = ok(client.post(URL, json=body(staff_member_id=staff_id)), 201)["id"]
    url = f"{URL}/{override_id}"
    assert ok(client.patch(url, json={"reason": None}))["reason"] is None
    assert_error(client.patch(url, json={"ends_at": "2026-11-07T08:00:00-05:00"}), 422)
    assert_error(client.patch(url, json={"starts_at": "2026-11-07T14:00:00-05:00"}), 422)
    moved = ok(client.patch(url, json={"starts_at": "2026-11-07T10:00:00-05:00"}))
    assert moved["starts_at"].startswith("2026-11-07T15:00:00")
    for payload in ({}, {"clinic_id": 1}, {"staff_member_id": 2}, {"is_active": False}, {"starts_at": None}, {"id": 5}):
        assert_error(client.patch(url, json=payload), 422)


def test_update_cannot_create_an_overlap_nor_conflict_with_itself(client):
    staff_id = make_staff(client)
    ok(client.post(URL, json=body(staff_member_id=staff_id)), 201)
    other = ok(client.post(URL, json=body(staff_member_id=staff_id, starts_at="2026-11-08T09:00:00-05:00", ends_at="2026-11-08T13:00:00-05:00")), 201)["id"]
    assert_error(client.patch(f"{URL}/{other}", json={"starts_at": "2026-11-07T12:00:00-05:00"}), 409)
    assert client.patch(f"{URL}/{other}", json={"starts_at": "2026-11-08T10:00:00-05:00"}).status_code == 200


def test_status_requires_strict_boolean(client):
    override_id = ok(client.post(URL, json=body(clinic_id=make_clinic(client))), 201)["id"]
    for value in ("false", 1, None):
        assert_error(client.patch(f"{URL}/{override_id}/status", json={"is_active": value}), 422)


def test_list_filters(client):
    clinic_id, staff_id = make_clinic(client), make_staff(client)
    client.post(URL, json=body(clinic_id=clinic_id))
    client.post(URL, json=body(staff_member_id=staff_id, starts_at="2026-11-14T09:00:00-05:00", ends_at="2026-11-14T13:00:00-05:00"))
    client.post(URL, json=body(staff_member_id=staff_id, is_active=False, starts_at="2026-11-21T09:00:00-05:00", ends_at="2026-11-21T13:00:00-05:00"))

    def total(**params):
        return ok(client.get(URL, params=params))["total"]

    assert total() == 3
    assert total(clinic_id=clinic_id) == 1
    assert total(staff_member_id=staff_id) == 2
    assert total(is_active=False) == 1
    assert total(range_start="2026-11-13T00:00:00-05:00", range_end="2026-11-15T00:00:00-05:00") == 1
    assert_error(client.get(URL, params={"is_active": "x"}), 422)


def test_there_is_no_delete_endpoint(client):
    override_id = ok(client.post(URL, json=body(clinic_id=make_clinic(client))), 201)["id"]
    assert client.delete(f"{URL}/{override_id}").status_code == 405
