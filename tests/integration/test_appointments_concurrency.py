"""Dos reservas simultáneas del mismo intervalo: solo una puede confirmarse.

En producción la serialización la da `SELECT ... FOR UPDATE` sobre la fila del trabajador
(PostgreSQL). SQLite no tiene bloqueo por fila: aquí cada transacción empieza con
`BEGIN IMMEDIATE`, que serializa escritores y permite comprobar la lógica de la aplicación.
Esta prueba no verifica el bloqueo de PostgreSQL.
"""

import threading

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.modules.auth.auth_dependencies import get_current_user
from app.shared.database.base import Base
from app.shared.database.session import get_db
from tests.integration.all_models import import_all_models
from tests.integration.helpers import all_permissions_user, make_patient, make_staff, ok, open_clinic


def test_two_simultaneous_bookings_only_one_succeeds(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'concurrency.db'}", connect_args={"check_same_thread": False, "timeout": 20}
    )

    @event.listens_for(engine, "connect")
    def _no_implicit_transactions(dbapi_connection, _):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin_immediate(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    import_all_models()
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = all_permissions_user
    try:
        with TestClient(app) as setup_client:
            open_clinic(setup_client)
            staff_id = make_staff(setup_client)
            patients = [make_patient(setup_client) for _ in range(4)]
            body = {"day_of_week": 1, "starts_at": "09:00", "ends_at": "13:00", "valid_from": "2026-11-01"}
            ok(setup_client.post(f"/api/v1/staff-members/{staff_id}/schedules", json=body), 201)

        barrier = threading.Barrier(len(patients))
        statuses: list[int] = []

        def worker(patient_id: int) -> None:
            with TestClient(app) as client:
                barrier.wait()
                response = client.post("/api/v1/appointments", json={
                    "patient_id": patient_id, "staff_member_id": staff_id,
                    "starts_at": "2026-11-02T10:00:00-05:00", "ends_at": "2026-11-02T10:45:00-05:00",
                })  # fmt: skip
                statuses.append(response.status_code)

        threads = [threading.Thread(target=worker, args=(p,)) for p in patients]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)

        assert sorted(statuses) == [201, 409, 409, 409]
        with TestClient(app) as client:
            assert ok(client.get("/api/v1/appointments"))["total"] == 1
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
