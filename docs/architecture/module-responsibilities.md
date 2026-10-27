# Responsabilidades de los módulos

Cada módulo agrupa las entidades del modelo de datos que comparten un dominio funcional. La agrupación se definió al implementar la spec 00 (ver ADR-003 en [architecture-decisions.md](architecture-decisions.md)).

## Estado de los módulos

| Módulo | Entidades (tablas) | Estado | Spec |
|---|---|---|---|
| `roles` | `role`, `role_permission` | Completo (incluye permisos del rol) | 01, 10 |
| `permissions` | `permission` | Completo (modelo, endpoints, servicio, repositorio) | 02 |
| `special_conditions` | `special_condition` | Completo (modelo, endpoints, servicio, repositorio) | 03 |
| `specialties` | `specialty` | Completo (modelo, endpoints, servicio, repositorio) | 04 |
| `clinics` | `clinic` | Completo (modelo, endpoints, servicio, repositorio) | 05 |
| `persons` | `person` | Completo (modelo, endpoints, servicio, repositorio) | 06 |
| `patients` | `patient`, `patient_special_condition` | Completo (incluye condiciones especiales) | 07, 11 |
| `staff_members` | `staff_member`, `staff_role`, `staff_specialty` | Completo (incluye roles y especialidades) | 08, 09, 12 |
| `procedures` | `procedure` | Solo modelo y lectura (`ProcedureService`) | pendiente |
| `appointments` | `appointment`, `appointment_detail` | Completo (specs 17 y 18) | 17, 18 |
| `schedules` | `clinic_schedule`, `staff_schedule`, `schedule_exception`, `schedule_override` | Completo (specs 13 a 16) | 13-16 |
| `conversations` | `conversation`, `message`, `conversation_assignment` | Completo (specs 19 a 21; sin webhook) | 19-21 |


## Límites y dependencias

- Un módulo no importa los modelos de otro. Las relaciones entre entidades de distintos módulos se expresan con claves foráneas (por nombre de tabla) y no con relaciones ORM.
- `roles` no implementa `staff_role` (pertenece a `staff_members`), la autenticación ni la autorización efectiva (spec 01).
- Cuando un módulo necesite datos de otro, debe hacerlo mediante el servicio público del módulo propietario, no mediante su repositorio. Excepción documentada: `patients` y `staff_members` usan `PersonService` y, para listar por nombre, el helper de consulta `apply_name_search` de `persons` (hacen un `JOIN` de solo lectura con `person`).

Ver el detalle de cada módulo implementado en `docs/modules/`.

- Módulos nuevos: `availability` (sin tablas; cálculo único de disponibilidad), usado por `appointments`. `appointments` depende de `patients`, `staff_members` y `availability`; `conversations` depende de `persons` y `staff_members`; `schedules` depende de `clinics` y `staff_members`.
- `clinic` no se relaciona con citas ni con personal (ADR-006).
