# 09 — Staff Role

## Objetivo
Gestionar la asignación de roles a miembros del personal mediante la tabla `staff_role`. Esta relación no autentica usuarios ni protege endpoints; la autorización se implementará en una fase posterior.

## Tabla
`staff_role`
- `staff_member_id INTEGER NOT NULL` — FK a `staff_member.id`, parte de PK compuesta.
- `role_id INTEGER NOT NULL` — FK a `role.id`, parte de PK compuesta.
- PK (`staff_member_id`, `role_id`).

No agregar `id`, timestamps ni campos de estado a esta tabla salvo que se apruebe un cambio explícito del modelo.

## Endpoints
- `GET /staff-members/{staff_member_id}/roles` — listar roles asignados.
- `POST /staff-members/{staff_member_id}/roles` — asignar un rol.
- `DELETE /staff-members/{staff_member_id}/roles/{role_id}` — retirar una asignación.

## Contrato de asignación
`POST /staff-members/{staff_member_id}/roles`
```json
{ "role_id": 3 }
```

## Validaciones y reglas
1. `staff_member_id` debe identificar un registro existente de `staff_member`.
2. `role_id` debe identificar un registro existente de `role`.
3. No asignar roles inactivos (`role.is_active = false`).
4. La combinación `(staff_member_id, role_id)` debe ser única. La PK compuesta es la garantía definitiva ante concurrencia.
5. Una asignación repetida debe producir un conflicto coherente con el estándar HTTP del proyecto; no crear duplicados ni tratar el error de base de datos como éxito accidental.
6. Retirar una asignación elimina solo la fila de `staff_role`; nunca elimina al personal ni al rol.
7. Esta fase no debe impedir asignaciones por `person.is_active` o `employment_status`; esas reglas se aplicarán en la autorización y políticas operativas futuras. Si se decide bloquearlas aquí, documentar el cambio explícitamente.
8. No permitir asignar ni retirar roles por medio de `PATCH /staff-members`.
9. El endpoint de listado puede devolver únicamente roles activos por defecto, pero debe ofrecer una forma administrativa de ver asignaciones a roles que luego quedaron inactivos, si el proyecto necesita auditoría operativa.

## Respuesta
Devolver el vínculo y los datos mínimos del rol, por ejemplo `id`, `name`, `description`, `is_active`. No incluir permisos expandidos en este endpoint; esos se consultarán desde el módulo de roles/permisos.

## Pruebas
- Asignar un rol existente a personal existente.
- Rechazar IDs inexistentes.
- Rechazar roles inactivos.
- Rechazar asignación duplicada, incluso con solicitudes concurrentes.
- Retirar una asignación sin eliminar el rol ni el personal.
- Verificar que no se creen columnas adicionales en `staff_role`.
