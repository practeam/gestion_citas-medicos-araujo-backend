from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.integration.helpers import assert_error, make_patient, make_staff, ok
from tests.integration.test_appointments_api import schedule

URL = "/api/v1/procedures"


def create(client, name="Limpieza dental", base_price="50.00", minutes=30, **extra):
    return client.post(
        URL, json={"name": name, "base_price": base_price, "base_duration_minutes": minutes, **extra}
    )


def make(client, name="Limpieza dental", **extra) -> dict:
    return ok(create(client, name, **extra), 201)


# --- Creación -----------------------------------------------------------------


def test_create_procedure(client):
    result = ok(create(client, "Endodoncia", "250.50", 90, code="endo-1", description="Conducto"), 201)
    assert result["id"] == 1
    assert result["name"] == "Endodoncia"
    assert result["code"] == "ENDO-1"
    assert Decimal(result["base_price"]) == Decimal("250.50")
    assert result["base_duration_minutes"] == 90
    assert result["description"] == "Conducto"
    assert result["parent_procedure_id"] is None
    assert result["is_active"] is True
    assert result["created_at"] and result["updated_at"]


def test_create_without_code(client):
    assert make(client)["code"] is None
    assert make(client, "Otro")["code"] is None  # varios sin código no chocan


def test_create_with_zero_price(client):
    assert Decimal(make(client, base_price="0")["base_price"]) == 0


def test_create_normalizes_outer_spaces(client):
    assert make(client, "  Blanqueamiento  ")["name"] == "Blanqueamiento"


@pytest.mark.parametrize("name", ["", "   ", None])
def test_create_rejects_missing_or_blank_name(client, name):
    body = {"base_price": "10", "base_duration_minutes": 10}
    if name is not None:
        body["name"] = name
    response = client.post(URL, json=body)
    assert assert_error(response, 422)["data"]["details"]["errors"][0]["loc"] == ["body", "name"]


def test_create_rejects_name_too_long(client):
    assert_error(create(client, "x" * 151), 422)


def test_duplicate_name_ignores_case_and_outer_spaces(client):
    make(client, "Limpieza dental")
    assert_error(create(client, "limpieza DENTAL"), 409)
    assert_error(create(client, "  Limpieza dental "), 409)


def test_duplicate_code_after_normalization(client):
    make(client, "A", code="CODE-1")
    assert_error(create(client, "B", code=" code-1 "), 409)


@pytest.mark.parametrize("code", ["", "   "])
def test_create_rejects_blank_code(client, code):
    assert_error(create(client, code=code), 422)


@pytest.mark.parametrize("price", ["-1", "-0.01", "abc", "10.999", None])
def test_create_rejects_invalid_price(client, price):
    assert_error(create(client, base_price=price), 422)


@pytest.mark.parametrize("minutes", [0, -10, 30.5, "30", None])
def test_create_rejects_invalid_duration(client, minutes):
    assert_error(create(client, minutes=minutes), 422)


def test_create_rejects_system_managed_fields(client):
    for field in ("id", "is_active", "created_at", "updated_at"):
        assert_error(create(client, **{field: 1}), 422)


def test_create_with_missing_parent(client):
    assert_error(create(client, parent_procedure_id=999), 422)


def test_create_with_self_as_parent(client):
    # Al crear aún no existe el id: el "sí mismo" solo puede ocurrir al actualizar,
    # y un id aún no asignado es un padre inexistente.
    assert_error(create(client, parent_procedure_id=1), 422)


def test_create_with_parent_and_inactive_parent(client):
    parent = make(client, "Padre")
    child = make(client, "Hijo", parent_procedure_id=parent["id"])
    assert child["parent_procedure_id"] == parent["id"]
    client.patch(f"{URL}/{parent['id']}/status", json={"is_active": False})
    assert_error(create(client, "Otro hijo", parent_procedure_id=parent["id"]), 409)


# --- Consulta -----------------------------------------------------------------


def test_get_and_not_found(client):
    make(client)
    assert ok(client.get(f"{URL}/1"))["name"] == "Limpieza dental"
    assert_error(client.get(f"{URL}/999"), 404)


@pytest.mark.parametrize("item_id", ["0", "-1", "abc", "99999999999"])
def test_get_invalid_id(client, item_id):
    assert_error(client.get(f"{URL}/{item_id}"), 422)


def test_list_pagination(client):
    for index in range(5):
        make(client, f"Proc {index}")
    result = ok(client.get(URL, params={"page": 2, "page_size": 2}))
    assert result["total"] == 5 and result["page"] == 2 and result["page_size"] == 2
    assert [item["name"] for item in result["items"]] == ["Proc 2", "Proc 3"]
    assert ok(client.get(URL, params={"page": 9}))["items"] == []
    assert_error(client.get(URL, params={"page_size": 101}), 422)
    assert_error(client.get(URL, params={"page": 0}), 422)


def test_list_search_by_name_and_code(client):
    make(client, "Extracción de molar", code="EXT-01")
    make(client, "Limpieza", code="LMP-01")
    by_name = ok(client.get(URL, params={"search": "MOLAR"}))
    assert [item["name"] for item in by_name["items"]] == ["Extracción de molar"]
    by_code = ok(client.get(URL, params={"search": "lmp"}))
    assert [item["name"] for item in by_code["items"]] == ["Limpieza"]
    assert ok(client.get(URL, params={"search": "%"}))["total"] == 0  # comodín escapado


def test_list_filter_by_status(client):
    make(client, "Activo")
    inactive = make(client, "Inactivo")
    client.patch(f"{URL}/{inactive['id']}/status", json={"is_active": False})
    assert [i["name"] for i in ok(client.get(URL, params={"is_active": True}))["items"]] == ["Activo"]
    assert [i["name"] for i in ok(client.get(URL, params={"is_active": False}))["items"]] == [
        "Inactivo"
    ]
    assert ok(client.get(URL))["total"] == 2


def test_list_filter_by_parent(client):
    parent = make(client, "Padre")
    make(client, "Hijo 1", parent_procedure_id=parent["id"])
    make(client, "Hijo 2", parent_procedure_id=parent["id"])
    make(client, "Suelto")
    result = ok(client.get(URL, params={"parent_procedure_id": parent["id"]}))
    assert [item["name"] for item in result["items"]] == ["Hijo 1", "Hijo 2"]


def test_list_filter_by_price_range(client):
    for name, price in (("Barato", "10"), ("Medio", "50"), ("Caro", "200")):
        make(client, name, base_price=price)
    names = lambda params: [i["name"] for i in ok(client.get(URL, params=params))["items"]]  # noqa: E731
    assert names({"min_price": 50}) == ["Medio", "Caro"]
    assert names({"max_price": 50}) == ["Barato", "Medio"]
    assert names({"min_price": 10, "max_price": 50}) == ["Barato", "Medio"]
    assert_error(client.get(URL, params={"min_price": 100, "max_price": 10}), 422)
    assert_error(client.get(URL, params={"min_price": -1}), 422)


def test_list_sorting(client):
    for name, price in (("B", "20"), ("A", "30"), ("C", "10")):
        make(client, name, base_price=price)
    names = lambda params: [i["name"] for i in ok(client.get(URL, params=params))["items"]]  # noqa: E731
    assert names({"sort_by": "name"}) == ["A", "B", "C"]
    assert names({"sort_by": "base_price", "order": "desc"}) == ["A", "B", "C"]
    assert names({"sort_by": "base_price"}) == ["C", "B", "A"]
    assert_error(client.get(URL, params={"sort_by": "password"}), 422)


# --- Actualización ------------------------------------------------------------


def test_partial_updates_keep_other_fields(client):
    make(client, "Limpieza", base_price="50", minutes=30, code="LMP", description="d")
    renamed = ok(client.patch(f"{URL}/1", json={"name": "Limpieza profunda"}))
    assert renamed["name"] == "Limpieza profunda"
    assert (renamed["code"], renamed["base_duration_minutes"], renamed["description"]) == ("LMP", 30, "d")
    priced = ok(client.patch(f"{URL}/1", json={"base_price": "75.25"}))
    assert Decimal(priced["base_price"]) == Decimal("75.25") and priced["name"] == "Limpieza profunda"
    timed = ok(client.patch(f"{URL}/1", json={"base_duration_minutes": 45}))
    assert timed["base_duration_minutes"] == 45 and Decimal(timed["base_price"]) == Decimal("75.25")
    cleared = ok(client.patch(f"{URL}/1", json={"code": None, "description": None}))
    assert cleared["code"] is None and cleared["description"] is None


def test_update_keeping_own_name_and_code_is_not_a_conflict(client):
    make(client, "Limpieza", code="LMP")
    assert ok(client.patch(f"{URL}/1", json={"name": "LIMPIEZA", "code": "lmp"}))["name"] == "LIMPIEZA"


def test_update_duplicate_name_and_code(client):
    make(client, "Uno", code="C1")
    make(client, "Dos", code="C2")
    assert_error(client.patch(f"{URL}/2", json={"name": "uno"}), 409)
    assert_error(client.patch(f"{URL}/2", json={"code": "c1"}), 409)


def test_update_validations(client):
    make(client)
    assert_error(client.patch(f"{URL}/1", json={}), 422)
    assert_error(client.patch(f"{URL}/1", json={"name": None}), 422)
    assert_error(client.patch(f"{URL}/1", json={"name": "  "}), 422)
    assert_error(client.patch(f"{URL}/1", json={"base_price": -1}), 422)
    assert_error(client.patch(f"{URL}/1", json={"base_duration_minutes": 0}), 422)
    for field in ("id", "is_active", "created_at", "updated_at"):
        assert_error(client.patch(f"{URL}/1", json={field: 1}), 422)
    assert_error(client.patch(f"{URL}/999", json={"name": "X"}), 404)


def test_update_changes_updated_at_not_created_at(client, session_factory):
    make(client)
    with session_factory() as session:
        session.execute(
            text("UPDATE procedure SET created_at='2020-01-01 00:00:00', updated_at='2020-01-01 00:00:00'")
        )
        session.commit()
    result = ok(client.patch(f"{URL}/1", json={"description": "nueva"}))
    assert result["created_at"].startswith("2020-01-01")
    assert not result["updated_at"].startswith("2020-01-01")


def test_change_parent_and_detach(client):
    first, second, child = make(client, "P1"), make(client, "P2"), make(client, "Hijo")
    moved = ok(client.patch(f"{URL}/{child['id']}", json={"parent_procedure_id": first["id"]}))
    assert moved["parent_procedure_id"] == first["id"]
    moved = ok(client.patch(f"{URL}/{child['id']}", json={"parent_procedure_id": second["id"]}))
    assert moved["parent_procedure_id"] == second["id"]
    detached = ok(client.patch(f"{URL}/{child['id']}", json={"parent_procedure_id": None}))
    assert detached["parent_procedure_id"] is None


def test_update_parent_to_missing_self_or_inactive(client):
    parent, child = make(client, "Padre"), make(client, "Hijo")
    assert_error(client.patch(f"{URL}/{child['id']}", json={"parent_procedure_id": 999}), 422)
    assert_error(client.patch(f"{URL}/{child['id']}", json={"parent_procedure_id": child["id"]}), 422)
    client.patch(f"{URL}/{parent['id']}/status", json={"is_active": False})
    assert_error(client.patch(f"{URL}/{child['id']}", json={"parent_procedure_id": parent["id"]}), 409)


def test_existing_inactive_parent_does_not_block_other_edits(client):
    parent = make(client, "Padre")
    child = make(client, "Hijo", parent_procedure_id=parent["id"])
    client.patch(f"{URL}/{parent['id']}/status", json={"is_active": False})
    result = ok(
        client.patch(
            f"{URL}/{child['id']}", json={"parent_procedure_id": parent["id"], "description": "ok"}
        )
    )
    assert result["description"] == "ok" and result["parent_procedure_id"] == parent["id"]


def test_circular_hierarchy_is_rejected(client):
    a = make(client, "A")
    b = make(client, "B", parent_procedure_id=a["id"])
    c = make(client, "C", parent_procedure_id=b["id"])
    # Directo: A hijo de B (B ya es hijo de A).
    assert_error(client.patch(f"{URL}/{a['id']}", json={"parent_procedure_id": b["id"]}), 409)
    # Indirecto: A hijo de C (A → B → C).
    assert_error(client.patch(f"{URL}/{a['id']}", json={"parent_procedure_id": c["id"]}), 409)
    assert ok(client.get(f"{URL}/{a['id']}"))["parent_procedure_id"] is None


# --- Estado -------------------------------------------------------------------


def test_deactivate_and_activate_keeps_record(client):
    make(client)
    off = ok(client.patch(f"{URL}/1/status", json={"is_active": False}))
    assert off["is_active"] is False
    assert ok(client.get(f"{URL}/1"))["name"] == "Limpieza dental"
    assert ok(client.get(URL))["total"] == 1
    assert ok(client.patch(f"{URL}/1/status", json={"is_active": True}))["is_active"] is True


def test_status_validations(client):
    make(client)
    assert_error(client.patch(f"{URL}/1/status", json={"is_active": "yes"}), 422)
    assert_error(client.patch(f"{URL}/1/status", json={}), 422)
    assert_error(client.patch(f"{URL}/999/status", json={"is_active": False}), 404)


def test_deactivating_parent_does_not_change_children(client):
    parent = make(client, "Padre")
    child = make(client, "Hijo", parent_procedure_id=parent["id"])
    client.patch(f"{URL}/{parent['id']}/status", json={"is_active": False})
    assert ok(client.get(f"{URL}/{child['id']}"))["is_active"] is True


# --- Relación con appointment_detail -----------------------------------------


@pytest.fixture
def appointment(client):
    """Cita de 120 minutos (10:00-12:00)."""
    staff_id = make_staff(client)
    schedule(client, staff_id)
    body = {"patient_id": make_patient(client), "staff_member_id": staff_id,
            "starts_at": "2026-11-02T10:00:00-05:00", "ends_at": "2026-11-02T12:00:00-05:00"}  # fmt: skip
    return ok(client.post("/api/v1/appointments", json=body), 201)["id"]


def details_url(appointment_id: int) -> str:
    return f"/api/v1/appointments/{appointment_id}/details"


def test_catalog_changes_do_not_alter_existing_appointment_details(client, appointment):
    procedure = make(client, "Resina", base_price="120.00", minutes=30)
    detail = ok(client.post(details_url(appointment), json={"procedure_id": procedure["id"]}), 201)
    assert Decimal(detail["unit_price"]) == Decimal("120.00") and detail["duration_minutes"] == 30

    ok(client.patch(f"{URL}/{procedure['id']}", json={"base_price": "300.00", "base_duration_minutes": 90}))

    item = ok(client.get(details_url(appointment)))[0]
    assert Decimal(item["unit_price"]) == Decimal("120.00") and item["duration_minutes"] == 30


def test_inactive_procedure_cannot_be_added_to_appointments(client, appointment):
    procedure = make(client, "Resina")
    client.patch(f"{URL}/{procedure['id']}/status", json={"is_active": False})
    assert_error(client.post(details_url(appointment), json={"procedure_id": procedure["id"]}), 409)


def delete_procedure(session_factory, procedure_id: int) -> None:
    with session_factory() as session:
        session.connection().exec_driver_sql("PRAGMA foreign_keys=ON")
        session.execute(text("DELETE FROM procedure WHERE id=:id"), {"id": procedure_id})
        session.commit()


def test_referenced_procedure_cannot_be_physically_deleted(client, session_factory, appointment):
    procedure = make(client, "Resina")
    ok(client.post(details_url(appointment), json={"procedure_id": procedure["id"]}), 201)
    with pytest.raises(IntegrityError):
        delete_procedure(session_factory, procedure["id"])


def test_parent_with_children_cannot_be_physically_deleted(client, session_factory):
    parent = make(client, "Padre")
    make(client, "Hijo", parent_procedure_id=parent["id"])
    with pytest.raises(IntegrityError):
        delete_procedure(session_factory, parent["id"])
