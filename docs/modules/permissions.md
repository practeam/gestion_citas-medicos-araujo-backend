# Módulo `permissions`

## Propósito

Administrar el catálogo de permisos (spec 02). Cada permiso es una acción autorizable que más adelante se asignará a roles. No implementa `role_permission` ni autorización efectiva.

## Persistencia

`permission` (`id`, `name` VARCHAR(120) único, `description`, `is_active`). Sin campos de auditoría, según el modelo de datos.

## Endpoints

Prefijo `/api/v1/permissions`, envoltorio común de la Skill 02. Detalle de campos en OpenAPI.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/permissions` | 201 | 409, 422 |
| GET | `/permissions` | 200 | 422 |
| GET | `/permissions/{permission_id}` | 200 | 404, 422 |
| PATCH | `/permissions/{permission_id}` | 200 | 404, 422 |
| PATCH | `/permissions/{permission_id}/status` | 200 | 404, 422 |

- **Listado:** `page`, `page_size` (1–100), filtros `name` (contiene) e `is_active`; orden por `id`. Los permisos inactivos se incluyen salvo que se filtre `is_active=true`.
- **PATCH `/permissions/{permission_id}`:** solo `description` (obligatoria en el cuerpo; `null` la borra).
- **PATCH `.../status`:** `{"is_active": true|false}` con booleano estricto.

## Reglas de negocio

- `name` debe cumplir `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$` tras eliminar los espacios externos (máx. 120 caracteres).
- **Unicidad:** como el formato solo admite minúsculas, la comparación exacta equivale a una insensible a mayúsculas. La restricción `UNIQUE` de la base de datos respalda la comprobación ante concurrencia (se traduce a 409).
- **`name` es inmutable:** el cuerpo del PATCH no lo admite y enviarlo produce 422 (`extra="forbid"`).
- Desactivar un permiso solo cambia `is_active`; el registro no se elimina y sigue siendo consultable.
- No existe borrado, relación con roles ni creación automática de permisos. El catálogo de permisos del sistema vive en `auth_permission_catalog.py` y se sincroniza con `scripts/seed_security.py` (spec 23, ver [auth.md](auth.md)); los endpoints exigen `permission.*`.

## Errores y logs

`PermissionNotFoundError` (404) y `PermissionNameAlreadyExistsError` (409). Eventos: `permission.created`, `permission.updated`, `permission.status_changed`.

## Pruebas

`tests/unit/test_permission_schemas.py` y `tests/integration/test_permissions_api.py`.
