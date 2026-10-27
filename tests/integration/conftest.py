from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.modules.permissions.models.permission_model import Permission
from app.modules.roles.models.role_model import Role
from app.modules.roles.models.role_permission_model import RolePermission
from app.shared.database.base import Base
from app.shared.database.session import get_db


@pytest.fixture
def session_factory() -> Iterator[sessionmaker[Session]]:
    """Base SQLite en memoria con las tablas `role`, `permission` y `role_permission`."""
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine, tables=[Role.__table__, Permission.__table__, RolePermission.__table__]
    )
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()
