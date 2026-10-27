"""Utilidades compartidas por las pruebas de integración (crean datos vía API o SQL)."""

from decimal import Decimal

from sqlalchemy import text

_counter = {"n": 0}


def unique(prefix: str) -> str:
    _counter["n"] += 1
    return f"{prefix}{_counter['n']}"


def assert_error(response, code: int) -> dict:
    body = response.json()
    assert response.status_code == code, body
    assert body["error"] is True and body["code"] == code
    assert body["data"]["result"] is None
    return body


def ok(response, code: int = 200):
    body = response.json()
    assert response.status_code == code, body
    assert body["error"] is False and body["code"] == code
    return body["data"]["result"]


def make_person(client, first_name="Ana", last_name="Pérez", **extra) -> int:
    response = client.post("/api/v1/persons", json={"first_name": first_name, "last_name": last_name, **extra})
    return ok(response, 201)["id"]


def make_staff(client, **person_extra) -> int:
    person_id = make_person(client, **person_extra)
    return ok(client.post("/api/v1/staff", json={"person_id": person_id}), 201)["id"]


def make_patient(client, **person_extra) -> int:
    person_id = make_person(client, **person_extra)
    return ok(client.post("/api/v1/patients", json={"person_id": person_id}), 201)["id"]


def make_role(client, name: str | None = None, active: bool = True) -> int:
    role_id = ok(client.post("/api/v1/roles", json={"name": name or unique("rol")}), 201)["id"]
    if not active:
        client.patch(f"/api/v1/roles/{role_id}/status", json={"is_active": False})
    return role_id


def make_permission(client, name: str | None = None, active: bool = True) -> int:
    name = name or f"{unique('recurso')}.leer"
    permission_id = ok(client.post("/api/v1/permissions", json={"name": name}), 201)["id"]
    if not active:
        client.patch(f"/api/v1/permissions/{permission_id}/status", json={"is_active": False})
    return permission_id


def make_specialty(client, name: str | None = None, active: bool = True) -> int:
    specialty_id = ok(client.post("/api/v1/specialties", json={"name": name or unique("esp")}), 201)["id"]
    if not active:
        client.patch(f"/api/v1/specialties/{specialty_id}/status", json={"is_active": False})
    return specialty_id


def make_condition(client, name: str | None = None, active: bool = True) -> int:
    condition_id = ok(
        client.post("/api/v1/special-conditions", json={"name": name or unique("cond")}), 201
    )["id"]
    if not active:
        client.patch(f"/api/v1/special-conditions/{condition_id}/status", json={"is_active": False})
    return condition_id


def make_clinic(client, name: str | None = None, time_zone: str | None = None) -> int:
    clinic_id = ok(
        client.post("/api/v1/clinics", json={"name": name or unique("sede"), "address": "Av. 1"}), 201
    )["id"]
    if time_zone:
        raise_if_no_tz = time_zone  # la zona horaria no se expone en la API: se fija por SQL
        _ = raise_if_no_tz
    return clinic_id


def set_clinic_time_zone(session_factory, clinic_id: int, time_zone: str) -> None:
    with session_factory() as session:
        session.execute(
            text("UPDATE clinic SET time_zone=:tz WHERE id=:id"), {"tz": time_zone, "id": clinic_id}
        )
        session.commit()


def set_employment_status(session_factory, staff_id: int, status: str) -> None:
    with session_factory() as session:
        session.execute(
            text("UPDATE staff_member SET employment_status=:s WHERE id=:id"),
            {"s": status, "id": staff_id},
        )
        session.commit()


def make_procedure(
    session_factory,
    name: str | None = None,
    base_price: str = "100.00",
    base_duration_minutes: int = 30,
    is_active: bool = True,
) -> int:
    """Los procedimientos no tienen API todavía: se insertan directamente."""
    with session_factory() as session:
        result = session.execute(
            text(
                "INSERT INTO procedure (name, base_price, base_duration_minutes, is_active) "
                "VALUES (:n, :p, :d, :a)"
            ),
            {"n": name or unique("proc"), "p": Decimal(base_price), "d": base_duration_minutes, "a": is_active},
        )
        session.commit()
        return result.lastrowid
