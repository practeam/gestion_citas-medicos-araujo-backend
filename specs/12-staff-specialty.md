# 12 — Staff Specialty

## Objetivo
Gestionar las especialidades que tiene asociadas cada miembro del personal mediante `staff_specialty`. Esta relación no sustituye futuras validaciones de elegibilidad clínica para realizar procedimientos.

## Tabla
`staff_specialty`
- `staff_member_id INTEGER NOT NULL` — FK a `staff_member.id`, parte de PK compuesta.
- `specialty_id INTEGER NOT NULL` — FK a `specialty.id`, parte de PK compuesta.
- PK (`staff_member_id`, `specialty_id`).

No agregar `id`, timestamps ni campos adicionales sin aprobar cambios al modelo.

## Endpoints
- `GET /staff-members/{staff_member_id}/specialties`
- `PUT /staff-members/{staff_member_id}/specialties/{specialty_id}` — asignar la especialidad idempotentemente.
- `DELETE /staff-members/{staff_member_id}/specialties/{specialty_id}` — quitar la asociación.

## Validaciones y reglas
1. El miembro del personal y la especialidad deben existir.
2. No asignar especialidades inactivas (`specialty.is_active = false`).
3. La combinación `(staff_member_id, specialty_id)` debe ser única.
4. Una asignación repetida mediante `PUT` debe responder de forma idempotente.
5. Retirar una asociación no elimina ni al miembro del personal ni a la especialidad.
6. No bloquear la asignación por estado laboral en esta fase, salvo que se decida expresamente. Las reglas para personal inactivo o terminado se aplicarán en procesos operativos y autorización.
7. No asignar especialidades automáticamente al registrar un trabajador.
8. Esta relación solo indica asociación declarada en el sistema; no constituye por sí sola una certificación ni una autorización para realizar un procedimiento.

## Respuesta
Devolver datos mínimos de la especialidad: `id`, `name`, `description`, `is_active`.

## Pruebas
- Asignación válida.
- Rechazo de IDs inexistentes y especialidad inactiva.
- Asignación repetida idempotente.
- Eliminación del vínculo sin borrar las entidades relacionadas.
- Verificar que el registro de personal no cree especialidades automáticamente.
