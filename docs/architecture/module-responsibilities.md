# Responsabilidades de los módulos

Cada módulo agrupa las entidades del modelo de datos que comparten un dominio funcional. La agrupación se definió al implementar la spec 00 (ver ADR-003 en [architecture-decisions.md](architecture-decisions.md)).

## Estado de los módulos

| Módulo | Entidades (tablas) | Estado | Spec |
|---|---|---|---|
| `roles` | `role`, `role_permission` | Completo (modelos, endpoints, servicio, repositorio) | 01 |
| `permissions` | `permission` | Completo (modelo, endpoints, servicio, repositorio) | 02 |
| `special_conditions` | `special_condition` | Solo modelo | 03 |
| `specialties` | `specialty` | Solo modelo | 04 |
| `clinics` | `clinic` | Solo modelo | 05 |
| `persons` | `person` | Solo modelo | 06 |
| `patients` | `patient`, `patient_special_condition` | Solo modelo | 07 |
| `staff_members` | `staff_member`, `staff_role`, `staff_specialty` | Solo modelo | 08 |
| `procedures` | `procedure` | Solo modelo | pendiente |
| `appointments` | `appointment`, `appointment_detail` | Solo modelo | pendiente |
| `schedules` | `clinic_schedule`, `staff_schedule`, `schedule_exception`, `schedule_override` | Solo modelo | pendiente |
| `conversations` | `conversation`, `message`, `conversation_assignment` | Solo modelo | pendiente |

"Solo modelo" significa que existe `models/` y la tabla está en la migración inicial; aún no hay router, servicio ni repositorio.

## Límites y dependencias

- Un módulo no importa los modelos de otro. Las relaciones entre entidades de distintos módulos se expresan con claves foráneas (por nombre de tabla) y no con relaciones ORM.
- `roles` no implementa `staff_role` (pertenece a `staff_members`), la autenticación ni la autorización efectiva (spec 01).
- Cuando un módulo necesite datos de otro, debe hacerlo mediante el servicio público del módulo propietario, no mediante su repositorio.

Ver el detalle de cada módulo implementado en `docs/modules/`.
