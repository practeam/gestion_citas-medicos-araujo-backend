# Convenciones de desarrollo

- Archivos Python en `snake_case`. Directorio de módulo con el nombre del dominio en plural; archivos internos con la entidad en singular como prefijo (`role_router.py`, `models/role_model.py`).
- Tablas y columnas en inglés, `snake_case`, tablas en singular (spec 00). Las restricciones usan la convención de nombres de `shared/database/base.py`; una restricción `CHECK` siempre lleva nombre explícito.
- Todo cambio de esquema va acompañado de una migración de Alembic y de la actualización de `alembic/env.py` si se añade un modelo.
- Configuración solo mediante `core/config.py`; los valores van en `.env` (no versionado) y sus nombres en `.env.example`.
- No incluir secretos reales en código, logs ni documentación.
- Estructura y dependencias: Skill 01. Contrato HTTP: Skill 02. Logging y errores: Skill 03. Documentación: Skill 04 (`.agents/skills/backend/`).
- Cualquier cambio en la estructura actualiza el árbol de [backend-architecture.md](../architecture/backend-architecture.md) en la misma tarea.

## Errores y códigos HTTP

| Excepción | HTTP |
|---|---|
| `NotFoundError` y sus subclases | 404 |
| `ConflictError` y sus subclases | 409 |
| `UnprocessableEntityError` y sus subclases (regla de dominio incumplida) | 422 |
| Validación de la solicitud (Pydantic/FastAPI) | 422 |
| Ruta inexistente / método no permitido | 404 / 405 |
| Cualquier otra excepción | 500 (mensaje genérico) |

Las excepciones funcionales de un módulo heredan de `AppError` (o de una de sus subclases) y se definen en `<entidad>_exceptions.py`.

## Pruebas

- `tests/unit/`: lógica aislada (schemas, formateo).
- `tests/integration/`: API con SQLite en memoria y restricciones del esquema. SQLite **no** sustituye una prueba contra PostgreSQL.
- Ejecutar: `.venv\Scripts\python -m pytest`.

## Fechas y horas

- Toda fecha-hora (`TIMESTAMPTZ`) se guarda y devuelve en UTC; la entrada exige zona horaria (`UTCDatetime`). Las horas locales de los horarios semanales (`TIME`) se interpretan con `APP_TIMEZONE`.
- Pruebas de concurrencia: la fixture normal usa SQLite en memoria; para hilos se usa SQLite en archivo con `BEGIN IMMEDIATE`. No sustituyen una prueba en PostgreSQL.
