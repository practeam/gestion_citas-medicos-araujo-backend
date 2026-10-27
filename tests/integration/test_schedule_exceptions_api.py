import pytest

from tests.integration.helpers import assert_error, make_clinic, make_staff, ok

URL = "/api/v1/schedule-exceptions"


def body(**overrides):
    base = {"clinic_id": None, "staff_member_id": None, "exception_type": "closure", "reason": "Mantenimiento",
            "starts_at": "2026-11-02T13:00:00-05:00", "ends_at": "2026-11-02T17:00:00-05:00"}  # fmt: skip
    return {**base, **overrides}


def test_create_clinic_exception(client):
    clinic_id = make_clinic(client)
    result = ok(client.post(URL, json=body(clinic_id=clinic_id)), 201)
    assert (result["clinic_id"], result["staff_member_id"]) == (clinic_id, None)
    assert result["exception_type"] == "closure" and result["reason"] == "Mantenimiento"
    assert result["starts_at"].startswith("2026-11-02T18:00:00")  # instante en UTC
    assert result["created_at"] and result["updated_at"]


def test_create_staff_exception_with_the_spec_contract(client):
    staff_id = make_staff(client)
    payload = body(staff_member_id=staff_id, exception_type="absence", reason="Ausencia programada",
                   starts_at="2026-11-03T09:00:00-05:00", ends_at="2026-11-03T12:00:00-05:00")  # fmt: skip
    result = ok(client.post(URL, json=payload), 201)
    assert (result["staff_member_id"], result["clinic_id"]) == (staff_id, None)


def test_exactly_one_target_is_required(client):
    clinic_id, staff_id = make_clinic(client), make_staff(client)
    assert_error(client.post(URL, json=body()), 422)  # ambos nulos
    assert_error(client.post(URL, json=body(clinic_id=clinic_id, staff_member_id=staff_id)), 422)  # ambos


def test_target_must_exist(client):
    assert_error(client.post(URL, json=body(clinic_id=999)), 422)
    assert_error(client.post(URL, json=body(staff_member_id=999)), 422)


@pytest.mark.parametrize(
    "overrides",
    [{"ends_at": "2026-11-02T13:00:00-05:00"},  # duración cero
     {"starts_at": "2026-11-02T18:00:00-05:00"},  # fin anterior al inicio
     {"starts_at": "2026-11-02T13:00:00"}, {"ends_at": "2026-11-02T17:00:00"},  # sin zona horaria
     {"starts_at": "no-fecha"}, {"exception_type": "vacation"}, {"exception_type": None},
     {"id": 1}, {"created_at": "2026-01-01T00:00:00Z"}],
)  # fmt: skip
def test_invalid_payloads(client, overrides):
    clinic_id = make_clinic(client)
    assert_error(client.post(URL, json=body(clinic_id=clinic_id, **overrides)), 422)


@pytest.mark.parametrize("kind", ["closure", "absence", "maintenance", "other"])
def test_all_closed_list_types_are_accepted(client, kind):
    assert client.post(URL, json=body(clinic_id=make_clinic(client), exception_type=kind)).status_code == 201


def test_different_offsets_are_normalized_to_the_same_instant(client):
    clinic_id = make_clinic(client)
    a = ok(client.post(URL, json=body(clinic_id=clinic_id, starts_at="2026-11-02T13:00:00-05:00", ends_at="2026-11-02T17:00:00-05:00")), 201)
    b = ok(client.post(URL, json=body(clinic_id=clinic_id, starts_at="2026-11-02T18:00:00Z", ends_at="2026-11-02T22:00:00Z")), 201)
    assert (a["starts_at"], a["ends_at"]) == (b["starts_at"], b["ends_at"])


def test_get_and_not_found(client):
    exception_id = ok(client.post(URL, json=body(clinic_id=make_clinic(client))), 201)["id"]
    assert ok(client.get(f"{URL}/{exception_id}"))["id"] == exception_id
    assert_error(client.get(f"{URL}/999"), 404)
    assert_error(client.get(f"{URL}/0"), 422)


def test_patch_fields_and_revalidation(client):
    clinic_id = make_clinic(client)
    exception_id = ok(client.post(URL, json=body(clinic_id=clinic_id)), 201)["id"]
    url = f"{URL}/{exception_id}"
    assert ok(client.patch(url, json={"reason": None, "exception_type": "other"}))["exception_type"] == "other"
    assert_error(client.patch(url, json={"ends_at": "2026-11-02T12:00:00-05:00"}), 422)  # antes del inicio
    assert_error(client.patch(url, json={"starts_at": "2026-11-02T18:00:00-05:00"}), 422)
    assert_error(client.patch(url, json={"starts_at": "2026-11-02T10:00:00"}), 422)  # sin zona horaria
    moved = ok(client.patch(url, json={"starts_at": "2026-11-02T08:00:00-05:00", "ends_at": "2026-11-02T09:00:00-05:00"}))
    assert moved["starts_at"].startswith("2026-11-02T13:00:00")
    assert_error(client.patch(f"{URL}/999", json={"reason": "x"}), 404)


def test_patch_target_must_stay_a_single_valid_target(client):
    clinic_id, staff_id = make_clinic(client), make_staff(client)
    url = f"{URL}/{ok(client.post(URL, json=body(clinic_id=clinic_id)), 201)['id']}"
    assert_error(client.patch(url, json={"staff_member_id": staff_id}), 422)  # quedarían ambos
    assert_error(client.patch(url, json={"clinic_id": None}), 422)  # quedaría ninguno
    assert_error(client.patch(url, json={"clinic_id": None, "staff_member_id": 999}), 422)  # objetivo inexistente
    moved = ok(client.patch(url, json={"clinic_id": None, "staff_member_id": staff_id}))
    assert (moved["clinic_id"], moved["staff_member_id"]) == (None, staff_id)


@pytest.mark.parametrize("payload", [{}, {"exception_type": None}, {"starts_at": None}, {"ends_at": None}, {"id": 1}, {"exception_type": "x"}])
def test_patch_rejects_invalid_payloads(client, payload):
    url = f"{URL}/{ok(client.post(URL, json=body(clinic_id=make_clinic(client))), 201)['id']}"
    assert_error(client.patch(url, json=payload), 422)


def test_list_filters(client):
    clinic_id, staff_id = make_clinic(client), make_staff(client)
    client.post(URL, json=body(clinic_id=clinic_id, starts_at="2026-11-02T09:00:00-05:00", ends_at="2026-11-02T10:00:00-05:00"))
    client.post(URL, json=body(staff_member_id=staff_id, exception_type="absence", starts_at="2026-11-03T09:00:00-05:00", ends_at="2026-11-03T12:00:00-05:00"))
    client.post(URL, json=body(staff_member_id=staff_id, exception_type="other", starts_at="2026-11-10T09:00:00-05:00", ends_at="2026-11-10T12:00:00-05:00"))

    def total(**params):
        return ok(client.get(URL, params=params))["total"]

    assert total() == 3
    assert total(clinic_id=clinic_id) == 1
    assert total(staff_member_id=staff_id) == 2
    assert total(exception_type="absence") == 1
    assert total(range_start="2026-11-03T00:00:00-05:00", range_end="2026-11-04T00:00:00-05:00") == 1
    assert total(range_start="2026-11-03T11:00:00-05:00", range_end="2026-11-03T11:30:00-05:00") == 1  # solape parcial
    assert total(range_start="2026-11-03T12:00:00-05:00", range_end="2026-11-03T13:00:00-05:00") == 0  # solo toca el borde
    assert total(range_start="2026-11-05T00:00:00-05:00") == 1
    assert [e["starts_at"][:10] for e in ok(client.get(URL))["items"]] == ["2026-11-02", "2026-11-03", "2026-11-10"]
    assert_error(client.get(URL, params={"exception_type": "vacation"}), 422)
    assert_error(client.get(URL, params={"range_start": "2026-11-03T00:00:00"}), 422)


def test_there_is_no_delete_endpoint(client):
    exception_id = ok(client.post(URL, json=body(clinic_id=make_clinic(client))), 201)["id"]
    assert client.delete(f"{URL}/{exception_id}").status_code == 405
