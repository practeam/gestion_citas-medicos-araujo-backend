# Sistema de Gestión Odontológica

Backend en FastAPI + PostgreSQL. Arquitectura y estructura: [docs/architecture/backend-architecture.md](docs/architecture/backend-architecture.md). Especificaciones: [specs/README.md](specs/README.md).

## Ejecución local

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env      # completar DATABASE_URL
alembic upgrade head        # crea las 22 tablas en PostgreSQL
uvicorn app.main:app --reload --app-dir src
```

La documentación interactiva de la API queda en `http://localhost:8000/docs`.

## Pruebas

```
python -m pytest
```

## Migraciones

- Aplicar: `alembic upgrade head`
- Revertir la última: `alembic downgrade -1`
- Ver el SQL sin ejecutarlo: `alembic upgrade head --sql`
