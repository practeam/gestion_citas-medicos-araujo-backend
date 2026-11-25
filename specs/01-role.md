# SPEC 01 — Entidad `role`

**Prioridad:** 1

## Objetivo

Administrar los roles disponibles en el sistema, sin implementar todavía la autenticación ni la protección de rutas.

## Endpoints requeridos

| Método | Endpoint | Función |
|---|---|---|
| POST | `/roles` | Crear un rol. |
| GET | `/roles` | Listar roles con paginación y filtros. |
| GET | `/roles/{role_id}` | Obtener un rol por ID. |
| PATCH | `/roles/{role_id}` | Modificar nombre y descripción. |
| PATCH | `/roles/{role_id}/status` | Activar o desactivar un rol. |

## Validaciones específicas

- `name` es obligatorio y no puede estar vacío ni contener únicamente espacios.
- El nombre debe normalizarse antes de comprobar su unicidad, eliminando los espacios externos.
- No se permiten nombres duplicados, considerando una política consistente de mayúsculas y minúsculas.
- `description` es opcional y admite texto extenso.
- `is_active` debe ser booleano.
- No se permite modificar `id` ni los campos de auditoría desde el cuerpo de la petición.

## Reglas de negocio

1. Los roles iniciales podrán ser `admin`, `receptionist`, `dentist` y `assistant`.
2. La creación de un rol no le concede permisos automáticamente.
3. Desactivar un rol impide utilizarlo en nuevas asignaciones cuando se implemente la relación con el personal.
4. No se deben borrar automáticamente los permisos asociados al desactivarlo.
5. No implementar todavía `staff_role`, la autenticación ni la autorización efectiva.
6. No crear automáticamente los roles iniciales en cada arranque de la aplicación. Deben cargarse mediante una estrategia controlada de datos iniciales.

## Pruebas particulares

- Nombre duplicado.
- Nombre vacío.
- ID inexistente.
- Desactivación.
- Actualización parcial.
