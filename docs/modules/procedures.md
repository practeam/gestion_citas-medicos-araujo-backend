# Módulo `procedures`

## Propósito

Catálogo de procedimientos odontológicos de la clínica (spec 17-0). Es la fuente de la que `appointments` copia precio y duración al agregar un detalle de cita. No implementa facturación, pagos, tratamientos clínicos ni asignación a odontólogos.

## Persistencia

`procedure` (`id`, `parent_procedure_id` FK a sí misma `RESTRICT`, `code` VARCHAR(50) único, `name` VARCHAR(150), `base_price` NUMERIC(10,2) ≥ 0, `base_duration_minutes` > 0, `description`, `is_active`, `created_at`, `updated_at`). La tabla ya existía en el modelo original (spec 00): esta spec no añade migraciones.

## Endpoints

Prefijo `/api/v1/procedures`, envoltorio común de la Skill 02. Detalle de campos en OpenAPI.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/procedures` | 201 | 409, 422 |
| GET | `/procedures` | 200 | 422 |
| GET | `/procedures/{procedure_id}` | 200 | 404, 422 |
| PATCH | `/procedures/{procedure_id}` | 200 | 404, 409, 422 |
| PATCH | `/procedures/{procedure_id}/status` | 200 | 404, 422 |

- **Listado:** `page`, `page_size` (1–100), `search` (nombre o código, contiene, sin distinguir mayúsculas), `is_active`, `parent_procedure_id`, `min_price`, `max_price` (`min_price > max_price` → 422), `sort_by` (`id`, `name`, `code`, `base_price`, `base_duration_minutes`, `created_at`; por defecto `id`) y `order`.
- **POST:** `name`, `base_price` y `base_duration_minutes` obligatorios; `code`, `parent_procedure_id` y `description` opcionales. Se crea activo.
- **PATCH:** actualización parcial (al menos un campo). `name`, `base_price` y `base_duration_minutes` no admiten `null`; `code`, `description` y `parent_procedure_id` sí (los borran).
- Los cuerpos rechazan campos no declarados, por lo que `id`, `is_active` (salvo en `/status`), `created_at` y `updated_at` no se pueden enviar en el alta ni en la edición.
- No existe `DELETE`: el catálogo solo se desactiva.

## Reglas de negocio

- `name` se normaliza (espacios externos) y su unicidad **no distingue mayúsculas**. La base de datos **no** tiene restricción única sobre `name` (el modelo original no la define), así que la comprobación es solo de aplicación y dos altas simultáneas con el mismo nombre podrían coexistir.
- `code` se normaliza (espacios externos y mayúsculas), no puede ser vacío y es único cuando existe; la restricción `UNIQUE` respalda la comprobación ante concurrencia (409). Varios procedimientos pueden no tener código.
- `base_price`: `Decimal` ≥ 0 (el cero es válido) con máximo 2 decimales y 10 dígitos. `base_duration_minutes`: entero estricto > 0 (se rechazan decimales y cadenas).
- **Jerarquía:** un procedimiento tiene como máximo un padre y puede tener varios hijos.
  - Padre inexistente → 422 (referencia en el cuerpo). Sí mismo como padre → 422 (solo posible al editar, porque al crear el `id` aún no existe).
  - Ciclo directo o indirecto (el nuevo padre es descendiente del procedimiento) → 409.
  - Padre desactivado → 409, tanto al crear como al cambiar de padre. Si el padre actual se desactiva después, las demás ediciones del hijo siguen permitidas y reenviar el mismo `parent_procedure_id` no se revalida.
  - Desactivar un padre no modifica a sus hijos.
- Desactivar solo cambia `is_active`: no elimina ni altera el histórico; un procedimiento inactivo no puede agregarse a nuevas citas (`appointments`, 409).
- Editar precio o duración **no** modifica los detalles de cita existentes: `appointment_detail` guarda su propio `unit_price` y `duration_minutes`.
- La integridad referencial (`ON DELETE RESTRICT`) impide borrar físicamente un procedimiento con detalles de cita o con hijos.
- No se crean procedimientos iniciales automáticamente; falta definir el mecanismo controlado de datos iniciales.

## Dependencias

`appointments` usa `ProcedureService.get` (lanza `ProcedureNotFoundError`). `procedures` no depende de otros módulos.

## Errores y logs

`ProcedureNotFoundError` (404); `ProcedureNameAlreadyExistsError`, `ProcedureCodeAlreadyExistsError`, `ParentProcedureInactiveError`, `ProcedureCircularHierarchyError` (409); `ParentProcedureNotFoundError`, `ProcedureSelfParentError`, `InvalidPriceRangeError` (422). Eventos: `procedure.created|updated|status_changed`.

## Pruebas

`tests/unit/test_procedure_schemas.py`, `tests/integration/test_procedures_api.py` (incluye la relación con `appointment_detail`). SQLite no sustituye una prueba contra PostgreSQL.
