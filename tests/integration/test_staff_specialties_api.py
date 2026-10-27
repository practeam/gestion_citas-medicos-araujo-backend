import pytest
from sqlalchemy import inspect, text

from tests.integration.helpers import assert_error, make_specialty, make_staff, ok


def url(staff_id, specialty_id=None):
    base = f"/api/v1/staff-members/{staff_id}/specialties"
    return base if specialty_id is None else f"{base}/{specialty_id}"


def test_assign_valid_specialty(client):
    staff_id, specialty_id = make_staff(client), make_specialty(client, "Ortodoncia")
    result = ok(client.put(url(staff_id, specialty_id)), 201)
    assert result["staff_member_id"] == staff_id
    assert (result["specialty"]["id"], result["specialty"]["name"]) == (specialty_id, "Ortodoncia")
    assert result["specialty"]["is_active"] is True


def test_put_is_idempotent(client, session_factory):
    staff_id, specialty_id = make_staff(client), make_specialty(client)
    ok(client.put(url(staff_id, specialty_id)), 201)
    ok(client.put(url(staff_id, specialty_id)), 200)
    ok(client.put(url(staff_id, specialty_id)), 200)
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM staff_specialty")).scalar() == 1


def test_concurrent_put_stays_idempotent(client, monkeypatch):
    from app.modules.staff_members.repositories.staff_specialty_repository import StaffSpecialtyRepository

    staff_id, specialty_id = make_staff(client), make_specialty(client)
    ok(client.put(url(staff_id, specialty_id)), 201)
    monkeypatch.setattr(StaffSpecialtyRepository, "get", lambda self, s, p: None)
    assert client.put(url(staff_id, specialty_id)).status_code == 200


def test_missing_ids(client):
    staff_id, specialty_id = make_staff(client), make_specialty(client)
    assert_error(client.put(url(999, specialty_id)), 404)
    assert_error(client.put(url(staff_id, 999)), 404)
    assert_error(client.get(url(999)), 404)
    assert_error(client.delete(url(999, specialty_id)), 404)
    assert_error(client.delete(url(staff_id, 999)), 404)
    assert_error(client.put(url(staff_id, 0)), 422)


def test_inactive_specialty_is_rejected(client):
    staff_id, specialty_id = make_staff(client), make_specialty(client, active=False)
    assert_error(client.put(url(staff_id, specialty_id)), 409)
    assert ok(client.get(url(staff_id))) == []


def test_list_and_remove_keep_entities(client):
    staff_id = make_staff(client)
    a, b = make_specialty(client, "A"), make_specialty(client, "B")
    client.put(url(staff_id, b))
    client.put(url(staff_id, a))
    assert [s["specialty"]["name"] for s in ok(client.get(url(staff_id)))] == ["A", "B"]
    ok(client.delete(url(staff_id, a)))
    assert [s["specialty"]["name"] for s in ok(client.get(url(staff_id)))] == ["B"]
    assert client.get(f"/api/v1/specialties/{a}").status_code == 200
    assert client.get(f"/api/v1/staff/{staff_id}").status_code == 200
    assert_error(client.delete(url(staff_id, a)), 404)


def test_inactive_staff_status_does_not_block_assignment(client, session_factory):
    from tests.integration.helpers import set_employment_status

    staff_id = make_staff(client)
    set_employment_status(session_factory, staff_id, "terminated")
    assert client.put(url(staff_id, make_specialty(client))).status_code == 201


def test_registering_staff_creates_no_specialties(client, session_factory):
    make_staff(client)
    with session_factory() as session:
        assert session.execute(text("SELECT COUNT(*) FROM staff_specialty")).scalar() == 0


def test_put_does_not_accept_a_body_and_table_has_no_extra_columns(client, session_factory):
    staff_id, specialty_id = make_staff(client), make_specialty(client)
    assert client.put(url(staff_id, specialty_id), json={"anything": 1}).status_code == 201
    with session_factory() as session:
        columns = {c["name"] for c in inspect(session.bind).get_columns("staff_specialty")}
    assert columns == {"staff_member_id", "specialty_id"}
