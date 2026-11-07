from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.modules.auth.auth_dependencies import get_current_user
from app.modules.dashboard.repositories.sql_functions import register_sqlite_functions
from app.shared.database.base import Base
from tests.integration.all_models import import_all_models
from tests.integration.helpers import all_permissions_user
from app.modules.whatsapp.whatsapp_dependencies import (
    get_object_storage,
    get_whatsapp_client,
    get_whatsapp_settings,
)
from app.shared.database.session import get_db
from tests.integration.fakes import FakeStorage, FakeWhatsAppClient, make_settings


@pytest.fixture
def session_factory() -> Iterator[sessionmaker[Session]]:
    """Base SQLite en memoria con todas las tablas del modelo."""
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(engine, "connect", lambda connection, _: register_sqlite_functions(connection))
    import_all_models()
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def whatsapp() -> FakeWhatsAppClient:
    """Doble de la API de WhatsApp: registra lo enviado y permite simular errores de Meta."""
    return FakeWhatsAppClient()


@pytest.fixture
def storage() -> FakeStorage:
    """R2 en memoria."""
    return FakeStorage()


@pytest.fixture
def anon_client(
    session_factory: sessionmaker[Session], whatsapp: FakeWhatsAppClient, storage: FakeStorage
) -> Iterator[TestClient]:
    """Cliente con la seguridad real (sin token): para probar autenticación y autorización."""

    def override_get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_whatsapp_client] = lambda: whatsapp
    app.dependency_overrides[get_object_storage] = lambda: storage
    app.dependency_overrides[get_whatsapp_settings] = lambda: make_settings()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def client(
    session_factory: sessionmaker[Session], whatsapp: FakeWhatsAppClient, storage: FakeStorage
) -> Iterator[TestClient]:
    """Cliente de las pruebas funcionales: un usuario de prueba con todos los permisos del catálogo.

    Solo sustituye la identificación (`get_current_user`); la comprobación del permiso de cada
    endpoint sigue siendo real. Los datos de seguridad de la base no se crean, para no alterar los
    conteos de personas, personal, roles y permisos de las demás pruebas.
    """

    def override_get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    user = all_permissions_user()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_whatsapp_client] = lambda: whatsapp
    app.dependency_overrides[get_object_storage] = lambda: storage
    app.dependency_overrides[get_whatsapp_settings] = lambda: make_settings()
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()
