"""Utilidades compartidas por las pruebas de integración (crean datos vía API o SQL)."""

from decimal import Decimal

from sqlalchemy import text

_counter = {"n": 0}


def all_permissions_user():
    """Usuario de prueba con todos los permisos del catálogo (sustituye a `get_current_user`)."""
    from app.modules.auth.auth_permission_catalog import PERMISSION_CATALOG
    from app.modules.auth.services.auth_service import AuthenticatedUser

    return AuthenticatedUser(
        person_id=0, staff_member_id=0, first_name="Test", last_name="Usuario",
        maternal_last_name=None, email=None, roles=(), permissions=frozenset(PERMISSION_CATALOG),
    )  # fmt: skip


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
    body = {"person_id": person_id, "email": f"{unique('staff')}@clinica.com", "password": "clave-segura-1"}
    return ok(client.post("/api/v1/staff", json=body), 201)["id"]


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


def make_clinic(client, name: str | None = None) -> int:
    body = {"name": name or unique("sede"), "address": "Av. 1"}
    return ok(client.post("/api/v1/clinics", json=body), 201)["id"]


def open_clinic(client, days=range(1, 7), shifts=(("09:00", "13:00"), ("14:00", "18:00"))) -> int:
    """Crea una clínica con horario habitual (por defecto lunes a sábado, dos turnos) si no existe ninguna."""
    existing = ok(client.get("/api/v1/clinics"))["items"]
    if existing:
        return existing[0]["id"]
    clinic_id = make_clinic(client)
    for day in days:
        for start, end in shifts:
            body = {"day_of_week": day, "starts_at": start, "ends_at": end, "valid_from": "2026-11-01"}
            ok(client.post(f"/api/v1/clinics/{clinic_id}/schedules", json=body), 201)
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
    """Inserta un procedimiento directamente con el modelo (atajo para pruebas de otros módulos)."""
    from app.modules.procedures.models.procedure_model import Procedure

    with session_factory() as session:
        procedure = Procedure(
            name=name or unique("proc"),
            base_price=Decimal(base_price),
            base_duration_minutes=base_duration_minutes,
            is_active=is_active,
        )
        session.add(procedure)
        session.commit()
        return procedure.id


def make_conversation(client, person_id: int | None = None, channel: str = "whatsapp") -> int:
    person_id = person_id or make_person(client)
    return ok(client.post("/api/v1/conversations", json={"person_id": person_id, "channel": channel}), 201)["id"]


def queue_message(client, conversation_id: int, content: str = "Hola", sender_type: str = "staff") -> dict:
    """Mensaje saliente en cola, como el que registra el servicio antes de enviarlo a WhatsApp.

    `POST /conversations/{id}/messages` ahora envía de verdad (exige ventana de 24 h y destinatario), así
    que las pruebas de estado e historial que solo necesitan un mensaje lo crean con el servicio.
    """
    from app.main import app
    from app.modules.conversations.schemas.message_schemas import MessageResponse
    from app.modules.conversations.services.message_service import MessageService
    from app.shared.database.session import get_db

    session = next(app.dependency_overrides[get_db]())
    try:
        message = MessageService(session).create_outbound(conversation_id, content, sender_type)
        return MessageResponse.model_validate(message).model_dump(mode="json")
    finally:
        session.close()
