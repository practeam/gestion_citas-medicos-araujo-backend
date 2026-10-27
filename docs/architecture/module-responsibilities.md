# Responsabilidades de los módulos

Cada módulo agrupa las entidades del modelo de datos que comparten un dominio funcional. La agrupación se definió al implementar la spec 00 (ver ADR-003 en [architecture-decisions.md](architecture-decisions.md)).

## Estado de los módulos

| Módulo | Entidades (tablas) | Estado | Spec |
|---|---|---|---|
| `roles` | `role`, `role_permission` | Completo (modelos, endpoints, servicio, repositorio) | 01 |
| `permissions` | `permission` | Completo (modelo, endpoints, servicio, repositorio) | 02 |
| `special_conditions` | `special_condition` | Completo (modelo, endpoints, servicio, repositorio) | 03 |
| `specialties` | `specialty` | Completo (modelo, endpoints, servicio, repositorio) | 04 |
| `clinics` | `clinic` | Completo (modelo, endpoints, servicio, repositorio) | 05 |
| `persons` | `person` | Completo (modelo, endpoints, servicio, repositorio) | 06 |
| `patients` | `patient`, `patient_special_condition` | Completo (modelo, endpoints, servicio, repositorio) | 07 |
| `staff_members` | `staff_member`, `staff_role`, `staff_specialty` | Completo (modelo, endpoints, servicio, repositorio) | 08 |
| `procedures` | `procedure` | Solo modelo | pendiente |
| `appointments` | `appointment`, `appointment_detail` | Solo modelo | pendiente |
| `schedules` | `clinic_schedule`, `staff_schedule`, `schedule_exception`, `schedule_override` | Solo modelo | pendiente |
| `conversations` | `conversation`, `message`, `conversation_assignment` | Solo modelo | pendiente |

En `patients` y `staff_members`, "Completo" excluye las tablas de unión (`patient_special_condition`, `staff_role`, `staff_specialty`), que solo tienen modelo. "Solo modelo" significa que existe `models/` y la tabla está en la migración inicial; aún no hay router, servicio ni repositorio.

## Límites y dependencias

- Un módulo no importa los modelos de otro. Las relaciones entre entidades de distintos módulos se expresan con claves foráneas (por nombre de tabla) y no con relaciones ORM.
- `roles` no implementa `staff_role` (pertenece a `staff_members`), la autenticación ni la autorización efectiva (spec 01).
- Cuando un módulo necesite datos de otro, debe hacerlo mediante el servicio público del módulo propietario, no mediante su repositorio. Excepción documentada: `patients` y `staff_members` usan `PersonService` y, para listar por nombre, el helper de consulta `apply_name_search` de `persons` (hacen un `JOIN` de solo lectura con `person`).

Ver el detalle de cada módulo implementado en `docs/modules/`.
