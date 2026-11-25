# 10 — Role Permission

## Objetivo
Gestionar qué permisos pertenecen a cada rol mediante `role_permission`. Este spec mantiene los permisos como nombres estables, por ejemplo `patient.create`; no implementa todavía la protección de rutas.

## Tabla
`role_permission`
- `role_id INTEGER NOT NULL` — FK a `role.id`, parte de PK compuesta.
- `permission_id INTEGER NOT NULL` — FK a `permission.id`, parte de PK compuesta.
- PK (`role_id`, `permission_id`).

No agregar `id`, timestamps ni campos de estado sin modificar formalmente el modelo.

## Endpoints
- `GET /roles/{role_id}/permissions` — listar permisos asignados al rol.
- `POST /roles/{role_id}/permissions` — asignar un permiso al rol.
- `DELETE /roles/{role_id}/permissions/{permission_id}` — retirar un permiso del rol.
- `GET /permissions/{permission_id}/roles` — opcional, consultar los roles que tienen el permiso.

## Contrato de asignación
`POST /roles/{role_id}/permissions`
```json
{ "permission_id": 5 }
```

## Validaciones y reglas
1. El rol y el permiso deben existir.
2. No asignar permisos inactivos (`permission.is_active = false`).
3. No asignar permisos a un rol inactivo (`role.is_active = false`). Primero se debe activar el rol.
4. La combinación `(role_id, permission_id)` debe ser única; la PK compuesta es la garantía final.
5. Las asignaciones repetidas deben producir un conflicto consistente.
6. Eliminar una asignación no elimina ni el rol ni el permiso.
7. Desactivar un rol o un permiso no elimina las filas de relación. La futura autorización debe ignorar roles/permisos inactivos.
8. No modificar las relaciones mediante `PATCH /roles/{role_id}` ni `PATCH /permissions/{permission_id}`.
9. Este módulo solo administra datos. No agregar middleware, tokens ni dependencia de autenticación todavía.

## Respuesta
Devolver el permiso asociado con campos mínimos: `id`, `name`, `description`, `is_active`. No duplicar reglas de formato general de errores o logging definidas en las skills del proyecto.

## Pruebas
- Asignación válida.
- Rol o permiso inexistente.
- Rechazo de rol inactivo y permiso inactivo.
- Rechazo de duplicados y comportamiento correcto ante concurrencia.
- Retirar vínculo sin borrar entidades.
- Permisos inactivos conservados en datos, pero identificados como inactivos.
