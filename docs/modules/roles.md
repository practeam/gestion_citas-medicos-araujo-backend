# Módulo `roles`

## Propósito

Administrar los roles disponibles en el sistema (spec 01). No implementa autenticación, autorización efectiva ni `staff_role`.

## Persistencia

- `role` (`id`, `name` VARCHAR(80) único, `description`, `is_active`).
- `role_permission` (tabla de unión; solo el modelo, sin endpoints todavía).

## Endpoints

Prefijo `/api/v1/roles`. El formato de respuesta es el envoltorio común de la Skill 02.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/roles` | 201 | 409, 422 |
| GET | `/roles` | 200 | 422 |
| GET | `/roles/{role_id}` | 200 | 404, 422 |
| PATCH | `/roles/{role_id}` | 200 | 404, 409, 422 |
| PATCH | `/roles/{role_id}/status` | 200 | 404, 422 |

El detalle de los campos está en OpenAPI (`/docs`).

- **Listado:** `page` (≥1, por defecto 1), `page_size` (1–100, por defecto 20), filtros `name` (contiene, sin distinguir mayúsculas) e `is_active`. Orden fijo por `id`. `data.result` = `{items, total, page, page_size}`.
- **PATCH `/roles/{role_id}`:** actualización parcial de `name` y `description`; exige al menos un campo; `name` no admite `null`; `description: null` la borra.
- **PATCH `.../status`:** cuerpo `{"is_active": true|false}` con booleano estricto.
- Los cuerpos rechazan campos no declarados (`extra="forbid"`), por lo que `id` no se puede modificar.

## Reglas de negocio

- `name` se normaliza eliminando los espacios externos; no puede quedar vacío.
- Unicidad **sin distinguir mayúsculas** (`Admin` y `admin` son el mismo nombre). Se conserva la capitalización enviada. La restricción `UNIQUE` de la base de datos (sensible a mayúsculas) actúa como respaldo ante concurrencia y se traduce a 409.
- Crear un rol no le concede permisos. Desactivarlo no borra los permisos asociados.
- Desactivar un rol solo cambia `is_active`; su efecto sobre nuevas asignaciones se aplicará cuando exista `staff_role`.
- Solo el rol `admin` se crea con la carga controlada `scripts/seed_security.py` (spec 23); los demás roles iniciales (`receptionist`, `dentist`, `assistant`) no se crean automáticamente.
- Todos los endpoints exigen JWT y el permiso `role.*` correspondiente (ver [auth.md](auth.md)).

## Errores

`RoleNotFoundError` (404) y `RoleNameAlreadyExistsError` (409), en `role_exceptions.py`. Eventos de log: `role.created`, `role.updated`, `role.status_changed` (solo con `role_id`).

## Pruebas

`tests/unit/test_role_schemas.py` y `tests/integration/test_roles_api.py` (nombre duplicado, nombre vacío, ID inexistente, desactivación, actualización parcial, paginación y filtros).

## Permisos del rol (spec 10)

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| GET | `/roles/{role_id}/permissions` | 200 | 404 |
| POST | `/roles/{role_id}/permissions` (`{"permission_id": n}`) | 201 | 404, 409, 422 |
| DELETE | `/roles/{role_id}/permissions/{permission_id}` | 200 | 404 |
| GET | `/permissions/{permission_id}/roles` | 200 | 404 |

- Rol y permiso deben existir (permiso inexistente en el cuerpo: 422) y **ambos** estar activos para asignar (409). Duplicados: 409 (PK compuesta como garantía final).
- Desactivar un rol o un permiso **no** borra los vínculos: el listado los devuelve con `is_active: false` y la futura autorización deberá ignorarlos. Se pueden retirar aunque estén inactivos.
- Solo administra datos; no hay middleware, tokens ni autenticación.
