# Sistema de Gestión Odontológica

Backend en FastAPI + PostgreSQL. Arquitectura y estructura: [docs/architecture/backend-architecture.md](docs/architecture/backend-architecture.md). Especificaciones: [specs/README.md](specs/README.md).

## Ejecución local

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env      # completar DATABASE_URL y JWT_SECRET_KEY
alembic upgrade head        # crea las 22 tablas en PostgreSQL
python scripts/seed_security.py   # rol admin, permisos y administrador inicial (idempotente)
uvicorn app.main:app --reload --app-dir src
```

La documentación interactiva de la API queda en `http://localhost:8000/docs` (botón *Authorize* con el JWT de `POST /api/v1/auth/login`). Credenciales iniciales: `admin@amin.com` / `admin123` (cámbielas). Detalle: [docs/modules/auth.md](docs/modules/auth.md).

## Pruebas

```
python -m pytest
```

## Migraciones

- Aplicar: `alembic upgrade head`
- Revertir la última: `alembic downgrade -1`
- Ver el SQL sin ejecutarlo: `alembic upgrade head --sql`
