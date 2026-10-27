# Módulo `specialties`

## Propósito

Catálogo de especialidades profesionales que se asignarán al personal (spec 04). No asigna especialidades al personal: `staff_specialty` aún no tiene endpoints.

## Persistencia

`specialty` (`id`, `name` VARCHAR(120) único, `description`, `is_active`, `created_at`, `updated_at`). `is_active` ya existía en el modelo original; `created_at` y `updated_at` se añadieron en la migración 0002 (ver ADR-005).

## Endpoints

Prefijo `/api/v1/specialties`, envoltorio común de la Skill 02. Detalle de campos en OpenAPI.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/specialties` | 201 | 409, 422 |
| GET | `/specialties` | 200 | 422 |
| GET | `/specialties/{specialty_id}` | 200 | 404, 422 |
| PATCH | `/specialties/{specialty_id}` | 200 | 404, 409, 422 |
| PATCH | `/specialties/{specialty_id}/status` | 200 | 404, 422 |

- **Listado:** `page`, `page_size` (1–100), `name` (contiene, sin distinguir mayúsculas), `is_active`, `sort_by` (`id`, `name`, `created_at`; por defecto `id`) y `order` (`asc`/`desc`).
- **PATCH:** actualización parcial de `name` y `description` (al menos un campo; `name` no admite `null`; `description: null` la borra).
- Los cuerpos rechazan campos no declarados, por lo que `id`, `created_at` y `updated_at` no se pueden modificar.

## Reglas de negocio

- `name` se normaliza (espacios externos) y su unicidad **no distingue mayúsculas**; la restricción `UNIQUE` de la base respalda la comprobación ante concurrencia (409).
- Desactivar solo cambia `is_active`: el registro no se elimina y sigue siendo consultable. No existe borrado.
- No se crean registros iniciales automáticamente; falta definir el mecanismo controlado de datos iniciales.

## Errores y logs

`SpecialtyNotFoundError` (404), `SpecialtyNameAlreadyExistsError` (409). Eventos: `specialty.created|updated|status_changed`.

## Pruebas

`tests/unit/test_specialty_schemas.py`, `tests/integration/test_specialties_api.py`.
