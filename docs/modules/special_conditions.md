# Módulo `special_conditions`

## Propósito

Catálogo de condiciones especiales que podrán asociarse a pacientes (spec 03). No asocia condiciones a pacientes ni contiene lógica clínica.

## Persistencia

`special_condition` (`id`, `name` VARCHAR(120) único, `description`, `is_active`, `created_at`, `updated_at`). `is_active` y la auditoría se añadieron en la migración 0002 (ver ADR-005).

## Endpoints

Prefijo `/api/v1/special-conditions`, envoltorio común de la Skill 02. Detalle de campos en OpenAPI.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/special-conditions` | 201 | 409, 422 |
| GET | `/special-conditions` | 200 | 422 |
| GET | `/special-conditions/{special_condition_id}` | 200 | 404, 422 |
| PATCH | `/special-conditions/{special_condition_id}` | 200 | 404, 409, 422 |
| PATCH | `/special-conditions/{special_condition_id}/status` | 200 | 404, 422 |

- **Listado:** `page`, `page_size` (1–100), `name` (contiene, sin distinguir mayúsculas), `is_active`, `sort_by` (`id`, `name`, `created_at`; por defecto `id`) y `order` (`asc`/`desc`).
- **PATCH:** actualización parcial de `name` y `description` (al menos un campo; `name` no admite `null`; `description: null` la borra).
- Los cuerpos rechazan campos no declarados, por lo que `id`, `created_at` y `updated_at` no se pueden modificar.

## Reglas de negocio

- `name` se normaliza (espacios externos) y su unicidad **no distingue mayúsculas**; la restricción `UNIQUE` de la base respalda la comprobación ante concurrencia (409).
- Desactivar solo cambia `is_active`: el registro no se elimina y sigue siendo consultable. No existe borrado.
- No se crean registros iniciales automáticamente; falta definir el mecanismo controlado de datos iniciales.

## Errores y logs

`SpecialConditionNotFoundError` (404), `SpecialConditionNameAlreadyExistsError` (409). Eventos: `special_condition.created|updated|status_changed`.

## Pruebas

`tests/unit/test_special_condition_schemas.py`, `tests/integration/test_special_conditions_api.py`.
