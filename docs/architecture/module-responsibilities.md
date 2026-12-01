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
| `procedures` | `procedure` | Completo (modelo, endpoints, servicio, repositorio) | 17-0 |
| `appointments` | `appointment`, `appointment_detail` | Completo (specs 17 y 18) | 17, 18 |
| `schedules` | `clinic_schedule`, `staff_schedule`, `schedule_exception`, `schedule_override` | Completo (specs 13 a 16) | 13-16 |
| `patient_guardians` | `patient_guardian` | Completo (spec 27): apoderados de pacientes | 27 |
| `agent` | `agent_job`, `conversation_agent_context` y, sobre `conversation`, `handler` y `handoff_*` | Completo (specs 29 a 31): responsable IA/personal, cola, worker, agente Strands, identificación, agendamiento, cancelación y reprogramación de citas | 29, 30, 31 |
| `reminders` | `appointment_reminder` (registro y cola de envíos) | Completo (spec 28): recordatorios de citas por WhatsApp, sin endpoints | 28 |
| `dashboard` | — (lee `patient` y `appointment`) | Completo (spec 24): indicadores y gráficas | 24 |
| `auth` | — (usa `person`, `staff_member`, `staff_role`, `role`, `role_permission`, `permission`) | Completo (spec 23): login, JWT, RBAC, bootstrap | 23 |
| `conversations` | `conversation`, `message`, `message_media`, `conversation_assignment` | Completo (specs 19 a 21, 26): conversaciones, bandeja, historial por cursor, mensajes y adjuntos | 19-21, 25, 26 |
| `whatsapp` | — (usa `conversation`, `message`, `message_media`, `person` mediante sus servicios) | Completo (spec 25): webhook de Meta, envío y archivos en R2 | 25 |


## Límites y dependencias

- Un módulo no importa los modelos de otro. Las relaciones entre entidades de distintos módulos se expresan con claves foráneas (por nombre de tabla) y no con relaciones ORM.
- `roles` no implementa `staff_role` (pertenece a `staff_members`), la autenticación ni la autorización efectiva (spec 01): eso es responsabilidad exclusiva de `auth` (ADR-009).
- `auth` es el único propietario de JWT, contraseñas y autorización. Los demás módulos dependen solo de `auth.auth_dependencies` (`require_permission`, `get_current_user`). `auth` lee la cadena de RBAC con su propio repositorio de solo lectura (excepción documentada a «no leer modelos de otro módulo») y usa los servicios públicos de `roles`, `permissions`, `persons` y `staff_members` solo en el bootstrap.
- `patient_guardians` depende de `patients` y `persons` (sus servicios públicos y el helper `apply_name_search`); ninguno de los dos depende de él. No duplica datos de `person` ni escribe en `patient`.
- `reminders` solo escribe en `appointment_reminder`. Lee `appointment`, `appointment_detail`, `procedure`, `patient` y `person` con `JOIN` en su repositorio (excepción documentada, como `dashboard`) y toma de `conversations` únicamente la normalización del teléfono (`phone_digits`). Su lógica no conoce WhatsApp: lo usa mediante `NotificationProvider`, cuya implementación reutiliza el cliente de `whatsapp`. `whatsapp` solo le entrega las confirmaciones de entrega (`ReminderService.apply_delivery_status`). Corre en un proceso aparte (`scripts/run_reminders.py`), no en uvicorn. Ver [reminders.md](../modules/reminders.md).
- `dashboard` solo lee: agrega `patient` y `appointment` con su propio repositorio (excepción documentada, igual que `availability`), usa `ClinicService` para la zona horaria y las constantes de estado de `appointments`. No escribe datos ni duplica reglas de otros módulos.
- Cuando un módulo necesite datos de otro, debe hacerlo mediante el servicio público del módulo propietario, no mediante su repositorio. Excepción documentada: `patients` y `staff_members` usan `PersonService` y, para listar por nombre, el helper de consulta `apply_name_search` de `persons` (hacen un `JOIN` de solo lectura con `person`).

- `whatsapp` es un adaptador: depende de `conversations` y `persons` (servicios públicos) y de `shared/storage`; `conversations` no lo conoce. Solo habla con Meta a través de `clients/whatsapp_client.py`. Excepción documentada: `conversations` hace un `JOIN` de solo lectura con `person` para la bandeja y, para resolver el contacto del webhook, usa `PersonService` (`find_by_phone`, `create`).

Ver el detalle de cada módulo implementado en `docs/modules/`.

- Módulos nuevos: `availability` (sin tablas; cálculo único de disponibilidad), usado por `appointments`. `appointments` depende de `patients`, `staff_members` y `availability`; `conversations` depende de `persons` y `staff_members`; `schedules` depende de `clinics` y `staff_members`.
- `clinic` no se relaciona con citas ni con personal en el modelo; `availability` usa la apertura de las clínicas activas como límite de la agenda del personal (ADR-008, que sustituye a ADR-006). `appointments` depende además de `availability` → `clinics`/`schedules` (solo lectura, vía `AvailabilityService`).
