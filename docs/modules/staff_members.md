# Módulo `staff_members`

## Propósito

Registro y administración del personal (spec 08). Cada miembro del personal referencia una persona existente; los datos personales viven solo en `person`. Ruta pública: `/staff`.

## Persistencia

`staff_member` (`id`, `person_id` único, `employee_number` único opcional, `hire_date`, `is_active`, `created_at`, `updated_at`, más `employment_status` del modelo original, que **no se expone**). `employee_number`, `is_active` y la auditoría se añadieron en la migración 0002 (ADR-005). `staff_role` y `staff_specialty` solo tienen modelo.

## Endpoints

Prefijo `/api/v1/staff`, envoltorio común de la Skill 02.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/staff` | 201 | 409, 422 |
| GET | `/staff` | 200 | 422 |
| GET | `/staff/{staff_id}` | 200 | 404, 422 |
| PATCH | `/staff/{staff_id}` | 200 | 404, 409, 422 |
| PATCH | `/staff/{staff_id}/status` | 200 | 404, 422 |

- Las respuestas incluyen `person` (resumen) leído de `person`.
- **Listado:** `name`, `document_number` (exacto), `employee_number` (exacto), `is_active`, `sort_by` (`id`, `created_at`, `employee_number`, `last_name`), `order`, paginación.
- **POST:** además de `person_id`, **`email` y `password` son obligatorios** (el personal inicia sesión con ellos, ver [auth.md](auth.md)). `password` tiene de 8 a 128 caracteres. El correo se guarda en `person.email` y la contraseña como hash Argon2id en `person.password_hash`; nunca se devuelven. Los dos se confirman junto con el registro del personal (si falla algo, la persona no cambia).
- **PATCH:** `employee_number`, `hire_date` y `password` (todos opcionales, al menos uno; `null` borra los dos primeros; `password` no admite `null`). Cambiar la contraseña exige el mismo permiso `staff_member.update`. El correo no se edita aquí.

## Reglas de negocio

- Igual que `patients`: la persona debe existir (422) y estar activa (409), y no puede tener dos registros de personal (409, respaldado por `UNIQUE`). `employee_number` normalizado y único (409), informado por el cliente.
- Registrar personal **no** asigna roles, especialidades ni clínicas.
- El correo debe ser único entre el personal, sin distinguir mayúsculas (409), porque es el identificador de login. Los **pacientes no necesitan correo ni contraseña** (siguen sin ellos).
- El correo de la persona se sobrescribe con el enviado al registrar al personal. `PATCH /persons/{id}` no valida que un correo nuevo choque con el de otro personal (pendiente).
- `StaffMemberService.create` acepta `email`/`password` omitidos solo para uso interno (bootstrap), siempre que la persona ya tenga ambos; si no, 422.
- Desactivar el personal no desactiva a la persona ni borra datos.
- `is_active` (spec 08) y `employment_status` (modelo original) coexisten sin relación definida: ver ADR-005.

## Errores y logs

`StaffMemberNotFoundError` (404), `StaffMemberPersonNotFoundError` (422), `StaffMemberPersonInactiveError` (409), `StaffMemberAlreadyExistsError` (409), `EmployeeNumberAlreadyExistsError` (409). Eventos `staff_member.created|updated|status_changed`.

## Pruebas

`tests/integration/test_staff_api.py`.

## Relaciones del personal (specs 09 y 12)

Rutas bajo `/api/v1/staff-members/{staff_member_id}/...` (la spec usa este prefijo; el CRUD del personal sigue en `/staff`).

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| GET | `/staff-members/{id}/roles` | 200 | 404 |
| POST | `/staff-members/{id}/roles` (`{"role_id": n}`) | 201 | 404, 409, 422 |
| DELETE | `/staff-members/{id}/roles/{role_id}` | 200 | 404 |
| GET | `/staff-members/{id}/specialties` | 200 | 404 |
| PUT | `/staff-members/{id}/specialties/{specialty_id}` | 201 (nueva) / 200 (ya asignada) | 404, 409 |
| DELETE | `/staff-members/{id}/specialties/{specialty_id}` | 200 | 404 |

- **Roles (`staff_role`):** el rol debe existir (422 si no) y estar activo (409); la PK compuesta impide duplicados (409, también ante concurrencia). El listado oculta por defecto los roles que quedaron inactivos; `include_inactive=true` los muestra (auditoría). No se bloquea por `person.is_active` ni `employment_status` en esta fase. Los roles no se modifican por `PATCH /staff`.
- **Especialidades (`staff_specialty`):** `PUT` es idempotente. Una especialidad inactiva no se asigna (409), pero una asociación existente se conserva. Es una asociación declarada, no una certificación.
- Quitar una asociación elimina solo la fila de unión. Las tablas no tienen columnas adicionales.
