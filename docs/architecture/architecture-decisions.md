# Decisiones arquitectónicas

## ADR-001: Monolito modular con FastAPI y PostgreSQL

- **Estado:** aceptada (definida por la Skill 01 del proyecto).
- **Contexto:** se necesita un backend único para varios canales de entrada, con reglas de negocio compartidas.
- **Decisión:** monolito modular organizado por dominios funcionales, con separación inspirada en Clean Architecture. Routers por módulo, composición en `api/routes.py` y registro en `main.py`.
- **Consecuencias:** las reglas de negocio no se duplican por canal. Las dependencias entre módulos deben mantenerse explícitas y sin ciclos.

## ADR-002: SQLAlchemy 2.x como ORM, sesión por solicitud y transacción en el servicio

- **Estado:** aceptada.
- **Decisión:** engine y sesiones centralizados en `shared/database/session.py`; los modelos heredan de `shared/database/base.py`. Los repositorios hacen `flush`; el servicio hace `commit` y traduce las violaciones de unicidad a errores funcionales.
- **Consecuencias:** ningún módulo crea conexiones propias. Las migraciones se versionan con Alembic.

## ADR-003: Agrupación de las 22 entidades en módulos, un archivo de modelo por tabla

- **Estado:** aceptada (propuesta por el agente al implementar la spec 00; modificable).
- **Contexto:** la spec 00 exige las 22 entidades, pero la agrupación en módulos no estaba definida.
- **Decisión:** agrupar por dominio según la tabla de [module-responsibilities.md](module-responsibilities.md). Cada módulo usa `models/<entidad>_model.py`. Las tablas de unión viven en el módulo de la entidad que las "posee" (p. ej. `role_permission` en `roles`, `staff_role` en `staff_members`).
- **Consecuencias:** `alembic/env.py` importa explícitamente todos los modelos. No se definieron relaciones ORM entre módulos para evitar importaciones cruzadas; se podrán añadir cuando un caso de uso las necesite.

## ADR-004: Contrato de errores y trazabilidad

- **Estado:** aceptada.
- **Decisión:** los errores funcionales heredan de `AppError` (`core/exceptions.py`) y los manejadores globales los convierten al envoltorio común de la Skill 02. Los errores de validación (422), de rutas/métodos (404/405) y los inesperados (500, mensaje genérico) usan el mismo envoltorio. El middleware asigna `request_id` (cabecera `X-Request-ID`) y registra resultado y duración; el traceback se registra una sola vez, en el manejador de errores inesperados.

## ADR-005: Ampliación del modelo de datos según las specs 03-08

- **Estado:** aceptada (autorizada por el responsable del proyecto al detectarse la discrepancia).
- **Contexto:** las specs 03 a 08 exigen campos que el modelo de datos original no tenía.
- **Decisión:** la migración `0002` es aditiva e incluye: `special_condition` (+`is_active`, `created_at`, `updated_at`); `specialty` (+`created_at`, `updated_at`); `clinic` (+`description`, `address` obligatoria, `phone`, `email`, auditoría, `name` único); `person` (`document_type`/`document_number` opcionales con `CHECK` ambos-o-ninguno, +`address`); `patient` (+`patient_number` único, `is_active`, auditoría); `staff_member` (+`employee_number` único, `is_active`, auditoría). Se conservan las columnas originales.
- **Consecuencias:** el downgrade de `person` falla si existen personas sin documento. Las columnas originales no cubiertas por las specs (`clinic.time_zone`, `patient.registered_at`, `patient.allows_reminders`, `staff_member.employment_status`) no se exponen en la API y conservan su valor por defecto.

## ADR-006: `clinic` no interviene en la disponibilidad de las citas

- **Estado:** aceptada (decisión del responsable del proyecto sobre el diagrama entidad-relación).
- **Contexto:** la spec 17 exigía validar la cita contra la disponibilidad de la clínica, pero en el modelo `clinic` no se relaciona con `appointment` ni con `staff_member`.
- **Decisión:** se modificó `specs/17-appointment.md`. La disponibilidad de una cita se calcula solo con los datos del personal (horarios semanales, overrides, excepciones y citas) en `AvailabilityService`. Los horarios semanales del personal se interpretan con `APP_TIMEZONE` (por defecto `America/Lima`) en lugar de `clinic.time_zone`.
- **Consecuencias:** no se aplican las reglas de las specs 14 y 16 que dependían de la clínica (el horario del personal no se intersecta con el de la clínica; un override de personal no se limita a la apertura de la clínica) ni las excepciones de clínica sobre las citas. Los horarios, excepciones y overrides de clínica se administran y se pueden calcular con `clinic_intervals`, pero no condicionan citas.

## ADR-007: Fechas-hora siempre en UTC con zona horaria obligatoria en la entrada

- **Estado:** aceptada.
- **Decisión:** `UTCDateTime` (tipo de columna) y `UTCDatetime` (schema de entrada) normalizan a UTC y exigen zona horaria. Evita que SQLite (pruebas) pierda el offset y garantiza que el mismo instante se devuelva igual en creación y lectura.

## Decisiones de la spec 00 aplicadas con un valor provisional

Estas decisiones no estaban definidas en el modelo de datos. Se aplicó la opción más conservadora para no bloquear la estructura; **requieren confirmación**.

| Tema | Valor aplicado | Pendiente |
|---|---|---|
| Borrado de registros referenciados | Todas las FK con `ON DELETE RESTRICT` | Política por entidad (eliminación lógica vs. restricción). |
| Estados (`appointment.status`, `conversation.status`, `message.delivery_status`, `exception_type`, `employment_status`) | Sin `CHECK`; solo `VARCHAR` | Listas de valores permitidos. |
| `message.direction` y `message.sender_type` | `CHECK` con los valores indicados en el modelo (`inbound`/`outbound`; `person`/`ai`/`staff`) | — |
| `day_of_week` en `clinic_schedule` y `staff_schedule` | `SMALLINT` sin `CHECK` | Convención del valor (p. ej. 1=lunes … 7=domingo). |
| Intervalo `starts_at < ends_at` en `clinic_schedule` y `staff_schedule`; `valid_until >= valid_from` | Sin `CHECK` (el modelo no los define) | Si se desean. |
| Solapamiento de citas | Solo índice `(staff_member_id, starts_at, ends_at)`; sin restricción de exclusión | Estrategia de concurrencia y qué estados ocupan agenda. |
| Prioridad de `schedule_override` frente a horarios y excepciones | No implementada | Regla de negocio. |
| `appointment_detail.duration_minutes` | Columna tal cual, sin semántica | Si es por unidad o por detalle completo. |
| `appointment_detail.quantity` | Incluida (el modelo en texto la define; el diagrama no) | Confirmar si se mantiene. |
| `message.external_message_id` único cuando no es nulo | Sin índice único parcial | Depende de las garantías del proveedor. |
| Una sola asignación abierta por conversación | Sin índice único parcial | Si solo se permite un trabajador a la vez. |
| `updated_at` | `onupdate` en el ORM (la base no lo actualiza si se modifica fuera de la aplicación) | Trigger en la base de datos, si se requiere. |
| Autenticación con `person.password_hash` | Solo columna; sin lógica | Spec de autenticación. |

### Discrepancias entre el diagrama y el documento de texto

El diagrama de relaciones usa en `clinic` los nombres `nombre`, `zona_horaria` y `estado`, y omite `quantity` en `appointment_detail`. Se siguió el documento de texto (`name`, `time_zone`, `is_active`, `quantity`), que cumple las convenciones de la spec 00 (inglés, `snake_case`).

### Decisiones provisionales de las specs 02-08

| Tema | Valor aplicado | Pendiente |
|---|---|---|
| Unicidad de nombres de catálogo (`role`, `special_condition`, `specialty`, `clinic`) | Sin distinguir mayúsculas ni espacios externos; se conserva la capitalización enviada | Confirmar la política (p. ej. guardar siempre en minúsculas). |
| `patient_number` y `employee_number` | Opcionales, informados por el cliente, normalizados (mayúsculas) y únicos; sin generación automática | Política de generación. |
| `staff_member.is_active` vs `employment_status` | Ambas columnas coexisten; la API solo usa `is_active` | Relación entre ambas. |
| Persona inexistente al registrar paciente/personal | 422 (dato inválido del cuerpo); persona inactiva o ya registrada → 409 | Confirmar los códigos. |
| Búsqueda por documento | Coincidencia exacta tras normalizar (privacidad) | Si se requiere búsqueda parcial. |
| Datos iniciales (roles, permisos, etc.) | No se cargan | Mecanismo controlado de datos iniciales. |
| Autorización de los endpoints | No implementada (fuera de alcance de las specs) | Spec de autenticación/autorización. |

### Decisiones provisionales de las specs 09-21

| Tema | Valor aplicado | Pendiente |
|---|---|---|
| Rutas de relaciones | Se usan las de las specs (`/staff-members/...`, `/roles/{id}/permissions`, `/patients/{id}/special-conditions`) aunque el CRUD del personal esté en `/staff` | Unificar el prefijo si se desea. |
| Rol, permiso, condición o especialidad inexistente en el cuerpo/ruta de relación | Recurso en la ruta → 404; referencia en el cuerpo → 422 | Confirmar los códigos. |
| Condición o especialidad inactiva ya asignada | La asociación existente se conserva y sus notas pueden editarse; no se asignan nuevas | Confirmar. |
| Excepciones de horario | Lista cerrada `closure`, `absence`, `maintenance`, `other`; sin `DELETE` ni cancelación (exigiría cambio de esquema) | Valores definitivos y política de cancelación. |
| Overrides activos solapados del mismo objetivo | Se rechazan (409) | — (recomendación de la spec). |
| Citas: estados que bloquean agenda | `pending` y `confirmed` | Confirmar que `pending` deba bloquear. |
| Citas: concurrencia | Bloqueo `SELECT ... FOR UPDATE` por trabajador; **no probado en PostgreSQL** (solo SQLite) y sin restricción de exclusión | Probar en PostgreSQL; valorar `EXCLUDE USING gist`. |
| Citas: auditoría de reprogramación | No existe infraestructura de auditoría; no se guarda | Definir. |
| Detalles de cita: precio | Solo el precio base del procedimiento (si se envía otro: 422); sin precios negociados | Política de precios personalizados y su autorización. |
| Detalles de cita: duración reservada | Debe ser ≥ suma de los detalles; el intervalo no se recalcula solo | Si debe recalcularse automáticamente. |
| Procedimientos | Sin API (no hay spec); `ProcedureService` solo lee | Spec del catálogo. |
| Mensajes salientes | `sender_type` ∈ `ai`, `staff`; contenido máx. 4096; no se bloquean en conversaciones cerradas | Confirmar. |
| Webhook de mensajes entrantes | **No implementado** (contrato y firma del proveedor sin definir) | Spec de integración. |
| `external_message_id` | Idempotencia en la aplicación por conversación; sin índice único parcial | Ámbito de unicidad según el proveedor. |
| Asignar conversación cerrada | Rechazado (409) | Confirmar. |
| Autenticación/autorización | No implementada; asignar o tener rol no concede acceso | Spec de seguridad. |

