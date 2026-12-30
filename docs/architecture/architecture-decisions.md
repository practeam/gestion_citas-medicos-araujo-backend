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

- **Estado:** sustituida por ADR-008 (spec 22). Se conserva como historial.
- **Contexto:** la spec 17 exigía validar la cita contra la disponibilidad de la clínica, pero en el modelo `clinic` no se relaciona con `appointment` ni con `staff_member`.
- **Decisión:** se modificó `specs/17-appointment.md`. La disponibilidad de una cita se calcula solo con los datos del personal (horarios semanales, overrides, excepciones y citas) en `AvailabilityService`. Los horarios semanales del personal se interpretan con `APP_TIMEZONE` (por defecto `America/Lima`) en lugar de `clinic.time_zone`.
- **Consecuencias:** no se aplican las reglas de las specs 14 y 16 que dependían de la clínica (el horario del personal no se intersecta con el de la clínica; un override de personal no se limita a la apertura de la clínica) ni las excepciones de clínica sobre las citas. Los horarios, excepciones y overrides de clínica se administran y se pueden calcular con `clinic_intervals`, pero no condicionan citas.

## ADR-008: La disponibilidad de las citas se intersecta con la apertura de la clínica

- **Estado:** aceptada (spec 22); sustituye a ADR-006.
- **Contexto:** la spec 22 exige que una cita solo se cree o reprograme si la clínica está abierta y el personal tiene disponibilidad efectiva en todo el intervalo. El modelo sigue sin relacionar `clinic` con `staff_member` ni con `appointment`.
- **Decisión:** `AvailabilityService.effective_staff_intervals` calcula `apertura de la clínica ∩ (horario semanal del personal ∪ overrides del personal) − excepciones del personal`. La apertura de la clínica incluye sus overrides (aperturas extraordinarias) y descuenta sus excepciones. Al no existir relación con una clínica concreta, se usa la **unión de las clínicas activas** (supuesto: una sola sede o sedes equivalentes; **pendiente de confirmar**). Sin clínica activa abierta no se puede reservar.
- **Consecuencias:** una apertura extraordinaria de la clínica no habilita a nadie por sí sola; un override individual nunca amplía la apertura. `staff_intervals` sigue devolviendo solo datos del personal (útil para consultas). Si en el futuro se relaciona al personal con una sede, bastará cambiar `open_clinic_intervals`.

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
| Datos iniciales (roles, permisos, etc.) | Solo el rol `admin`, el catálogo de permisos y el administrador, con `scripts/seed_security.py` (ADR-009); los demás catálogos no se cargan | Datos iniciales de los demás catálogos. |
| Autorización de los endpoints | Implementada en la spec 23 (ADR-009) | — |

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
| Procedimientos | Catálogo implementado (spec 17-0); ver decisiones abajo | — |
| Mensajes salientes | `sender_type` ∈ `ai`, `staff`; contenido máx. 4096; no se bloquean en conversaciones cerradas | Confirmar. |
| Webhook de mensajes entrantes | Implementado en el módulo `whatsapp` (spec 25, ADR-011) | — |
| `external_message_id` | Único **globalmente** con índice único parcial (el `wamid` de Meta lo es); idempotencia además en la aplicación (spec 25, ADR-011) | — |
| Asignar conversación cerrada | Rechazado (409) | Confirmar. |
| Autenticación/autorización | No implementada; asignar o tener rol no concede acceso | Spec de seguridad. |

| Procedimientos: unicidad del nombre | Sin distinguir mayúsculas ni espacios externos, solo en la aplicación (el modelo original no define `UNIQUE` en `procedure.name`); carrera posible en altas simultáneas | Confirmar si se añade restricción única (cambio de esquema). |
| Procedimientos: normalización de `code` | Espacios externos y mayúsculas (como `patient_number`) | Confirmar la política. |
| Procedimientos: códigos HTTP de la jerarquía | Padre inexistente o sí mismo → 422; ciclo o padre desactivado → 409 | Confirmar los códigos. |
| Procedimientos: `base_price` de cero | Permitido (la spec exige ≥ 0) | Confirmar si se admiten procedimientos gratuitos. |

## ADR-009: Autenticación JWT y autorización RBAC centralizadas en el módulo `auth`

- **Estado:** aceptada (spec 23).
- **Contexto:** hasta ahora ningún endpoint estaba protegido. El modelo ya tenía `person.password_hash` y la cadena `staff_member → staff_role → role → role_permission → permission`.
- **Decisión:** un único módulo `auth` implementa JWT (PyJWT, HMAC con algoritmo fijo por configuración), contraseñas Argon2id y RBAC. Los demás módulos solo usan `require_permission(...)` / `get_current_user`. Los permisos se leen de la base de datos en cada solicitud (sin caché) para que los cambios apliquen de inmediato. Se exigen como *scopes* de seguridad de FastAPI, por lo que OpenAPI declara el permiso de cada operación. No existe bypass para el rol `admin`: tiene todos los permisos activos mediante `role_permission`. El catálogo de permisos vive en código y se carga con `scripts/seed_security.py` (carga controlada, no al arrancar).
- **Consecuencias:** nueva dependencia de `PyJWT` y `argon2-cffi`; `JWT_SECRET_KEY` es obligatoria. Cada solicitud protegida hace dos consultas adicionales. El logout no revoca tokens (limitación documentada en [auth.md](../modules/auth.md)). `PATCH .../status` se trata como `<entidad>.update`.

## ADR-009: Autenticación JWT y autorización RBAC centralizadas en el módulo `auth`

- **Estado:** aceptada (spec 23).
- **Contexto:** hasta ahora ningún endpoint estaba protegido. El modelo ya tenía `person.password_hash` y la cadena `staff_member → staff_role → role → role_permission → permission`.
- **Decisión:** un único módulo `auth` implementa JWT (PyJWT, HMAC con algoritmo fijo por configuración), contraseñas Argon2id y RBAC. Los demás módulos solo usan `require_permission(...)` / `get_current_user`. Los permisos se leen de la base de datos en cada solicitud (sin caché) para que los cambios apliquen de inmediato. Se exigen como *scopes* de seguridad de FastAPI, por lo que OpenAPI declara el permiso de cada operación. No existe bypass para el rol `admin`: tiene todos los permisos activos mediante `role_permission`. El catálogo de permisos vive en código y se carga con `scripts/seed_security.py` (carga controlada, no al arrancar).
- **Consecuencias:** nueva dependencia de `PyJWT` y `argon2-cffi`; `JWT_SECRET_KEY` es obligatoria. Cada solicitud protegida hace dos consultas adicionales. El logout no revoca tokens (limitación documentada en [auth.md](../modules/auth.md)). `PATCH .../status` se trata como `<entidad>.update`.

## ADR-010: Dashboard de solo lectura con agregaciones en PostgreSQL y zona horaria de la clínica

- **Estado:** aceptada (spec 24).
- **Contexto:** el dashboard necesita conteos y series de `patient` y `appointment` por periodo. `clinic` no se relaciona con pacientes ni citas, así que no hay una clínica "dueña" de cada dato.
- **Decisión:** módulo `dashboard` de solo lectura con un único endpoint `GET /dashboard` (permiso `dashboard.read`) que devuelve tarjetas y gráficos juntos (7 consultas agregadas como máximo, sin JOIN). La zona horaria es la de la **primera clínica activa** (por `id`); sin clínica activa se usa `APP_TIMEZONE`. Los cortes de día/semana/mes se calculan en la base con `date_trunc(... AT TIME ZONE ...)`. Se añadieron los índices `ix_appointment_starts_at_status` e `ix_patient_registered_at` (migración 0004) porque los índices existentes de `appointment` empiezan por `staff_member_id` o `patient_id` y `patient.registered_at` no tenía ninguno.
- **Consecuencias:** en las pruebas (SQLite) la función `local_bucket` se emula con una función Python registrada en la conexión; PostgreSQL usa SQL nativo. Si en el futuro se asocia personal o pacientes a una sede, habrá que filtrar por sede y usar su zona horaria. Ver [dashboard.md](../modules/dashboard.md).

## ADR-011: Mensajería de WhatsApp como módulo adaptador, R2 para los archivos y paginación por cursor

- **Estado:** aceptada (spec 25).
- **Contexto:** hay que recibir y enviar mensajes de WhatsApp Business Cloud API para un único número, guardar adjuntos sin llenar PostgreSQL y consultar historiales que crecerán.
- **Decisión:**
  - Módulo `whatsapp` sin tablas, que solo adapta el contrato de Meta y delega la persistencia en `conversations`. No se crean `whatsapp_account`, tabla de historial de estados ni tabla de eventos de webhook: las credenciales van en variables de entorno, el estado vigente en `message.delivery_status` y la idempotencia en un índice único parcial de `message.external_message_id`.
  - Cambios de esquema limitados a mensajería (migración 0005, idempotente): `conversation.external_contact_id` (el contacto se reconoce por `wa_id` o BSUID, no por `person.phone`), `conversation.last_message_at` y `last_inbound_at` (ordenar la bandeja y aplicar la ventana de 24 h sin agregar `message`), tabla `message_media` y los índices de cursor y unicidad. El contacto no se asume paciente: si no se reconoce, se crea una `person` mínima.
  - Los binarios van a Cloudflare R2 (bucket privado) mediante `shared/storage` (boto3, API S3); en PostgreSQL solo `storage_key`. Los archivos se sirven a través del backend; la clave usa un nombre aleatorio, no el del usuario.
  - Historial y bandeja con **paginación por cursor** (keyset) sobre `(created_at, id)` y `(last_message_at, id)`, con índices a medida; sin cursor se muestran las últimas 24 h y el cliente retrocede con `next_cursor`. El listado por páginas existente se conserva.
  - El webhook es público y se autentica con el verify token y la firma HMAC del cuerpo crudo; es la única excepción al JWT (además del login) y al envoltorio JSON (la verificación devuelve el `hub.challenge` en texto plano).
  - Reintentos: un envío no es idempotente, así que solo se repite si la solicitud no llegó a Meta o fue rechazada por límite de tasa; las operaciones de archivos sí se reintentan. Un fallo en un evento del webhook responde 500 para que Meta reintente el lote, que es idempotente.
- **Consecuencias:** nuevas dependencias (`boto3`, `httpx` pasa de desarrollo a producción, `python-multipart`); el `POST /conversations/{id}/messages` pasa de «encolar» a **enviar** (exige ventana de 24 h y destinatario); una persona con teléfono no puede tener dos conversaciones abiertas por WhatsApp; el adjunto entrante se descarga dentro de la solicitud del webhook (volumen bajo; si crece, moverlo a una cola); un estado que llegue antes de guardarse el `wamid` se descarta. Detalle: [whatsapp-cloud-api.md](../integrations/whatsapp-cloud-api.md), [cloudflare-r2.md](../integrations/cloudflare-r2.md).

## ADR-012: Apoderados de pacientes como módulo propio con una tabla de relación y ENUM portable

- **Estado:** aceptada (spec 27).
- **Contexto:** hace falta relacionar pacientes con personas que los representan (N:M, con parentesco) sin duplicar datos personales ni modificar `patients` ni `persons`. El modelo original (spec 00) no incluía esta entidad.
- **Decisión:** módulo nuevo `patient_guardians` con la tabla `patient_guardian` (migración `0006`): `UNIQUE (patient_id, person_id)`, claves foráneas `RESTRICT` y un índice por `person_id`. `relationship` se implementa como **`VARCHAR` + `CHECK`** mapeado a un `enum` de Python, en lugar de un tipo `ENUM` nativo de PostgreSQL, para que funcione igual en SQLite (pruebas) y para no necesitar `ALTER TYPE` al añadir valores. Reutiliza `PatientService`, `PersonService` y los schemas de `persons`; el resumen del paciente se expone **sin `notes`**.
- **Consecuencias:** `patient` y `person` no cambian. Cambiar los valores permitidos exige una migración que reemplace el `CHECK`. Ver [patient_guardians.md](../modules/patient_guardians.md).

## ADR-013: Recordatorios de citas con cola en PostgreSQL, proveedor de notificaciones desacoplado y proceso aparte

- **Estado:** aceptada (spec 28).
- **Contexto:** hay que enviar cada día recordatorios de las citas de las próximas 12 horas, con envíos persistentes, sin duplicados y sin acoplar la lógica a WhatsApp. El proyecto no tenía cola, scheduler ni worker, y Redis/Valkey no forman parte de sus dependencias.
- **Decisión:**
  - Módulo nuevo `reminders` con la tabla `appointment_reminder` (migración `0008`), que es a la vez el **registro** y la **cola persistente**: `status = queued` es un trabajo pendiente. `UNIQUE (appointment_id, reminder_type)` garantiza la idempotencia en la base de datos; no se depende solo de comprobaciones en Python. Se añadieron `next_attempt_at` (reintentos con espera) y `locked_at` (detectar trabajos interrumpidos) a los campos de la spec.
  - Una cola basada en PostgreSQL en lugar de Redis/Valkey: reutiliza la base existente, sobrevive a reinicios y no añade infraestructura. El worker toma un trabajo con un `UPDATE ... WHERE status = 'queued'` atómico (comparar y cambiar), de modo que varios workers no procesan el mismo trabajo; el resto de la concurrencia se aísla con una transacción por trabajo.
  - Contrato `NotificationProvider` con una sola implementación, `WhatsAppNotificationProvider`, que reutiliza `WhatsAppClient` y la configuración de `whatsapp` (sin segundo cliente HTTP). `ReminderService` no importa nada de WhatsApp; el canal se elige solo en `reminder_dependencies.py`.
  - Programador y worker corren **fuera de uvicorn**, en un proceso aparte (`scripts/run_reminders.py`), con la biblioteca estándar (sin APScheduler). No se usan `BackgroundTasks` ni estado en memoria.
  - Un resultado desconocido (tiempo de espera, 5xx o respuesta ilegible tras enviar) deja el recordatorio en `uncertain` y **no se reintenta**: un envío no es idempotente. Para distinguirlo se añadió `WhatsAppApiError.outcome_unknown` al cliente existente. Un trabajo `processing` sin avance (worker caído) también pasa a `uncertain`.
  - La confirmación de entrega (`delivered`) llega por el webhook existente: si el estado no corresponde a un mensaje de la bandeja, se ofrece a `ReminderService.apply_delivery_status`.
  - El contenido se arma al **enviar**, con los datos vigentes de la cita; el worker vuelve a validar todo y marca `skipped` lo que ya no procede.
- **Consecuencias:** `reminders` lee `appointment`, `patient`, `person` y `procedure` con `JOIN` (excepción documentada, como `dashboard`) y toma de `conversations` solo la normalización del teléfono (`phone_digits`). Una cita se recuerda **una sola vez**, aunque se reprograme. La ventana de 12 h desde las 07:00 cubre hasta las 19:00: las citas posteriores de ese día no reciben recordatorio (decisión de la spec). Si el proceso estuvo caído a las 07:00, ese día no se recupera automáticamente (se puede ejecutar `enqueue` a mano; es idempotente). Ver [reminders.md](../modules/reminders.md).

## ADR-014: Agente conversacional con Strands, responsable por conversación y cola en PostgreSQL

- **Estado:** aceptada (spec 29; el cambio de esquema fue autorizado por el responsable del proyecto).
- **Contexto:** los mensajes de WhatsApp deben poder ser respondidos por una IA o por el personal, con cualquier modelo de IA, sin que ambos respondan a la vez y sin bloquear el webhook de Meta.
- **Decisión:**
  - Módulo nuevo `agent` con la tabla `agent_job` (migración `0009`), cola persistente en PostgreSQL con un único trabajo activo por conversación (índice único parcial). Mismo patrón que `reminders` (ADR-013): reclamo atómico, reintentos con espera, recuperación de trabajos huérfanos y worker en proceso aparte.
  - `conversation.handler` (`ai`/`staff`) más `handoff_requested_at` y `handoff_reason`: un único responsable. Asignar, o que el personal escriba, pausa la IA; devolver a la IA es una acción explícita. La derivación deja la conversación **sin asignar y destacada** (no hay regla de reparto definida).
  - El webhook solo notifica al puerto `InboundMessageListener` y el listener únicamente encola. `whatsapp` no importa `agent`; el punto de composición es `whatsapp_dependencies.get_inbound_listener`.
  - El agente usa **Strands Agents SDK** detrás de una interfaz propia (`ConversationAgent`) y de una fábrica de modelos (`model_factory`) que es el único lugar que nombra proveedores; cada proveedor se importa de forma perezosa. El agente no tiene memoria: el contexto se reconstruye de `message` en cada turno.
  - La derivación es una herramienta del agente (resultado estructurado), no un análisis del texto. Las reglas críticas (medios no soportados, límite por hora, doble comprobación del responsable) están en el código, no en el prompt.
  - `OutboundService.send_text` admite `sender_type='ai'`; cuando el emisor es el personal, pausa la IA.
- **Consecuencias:** `agent` lee `conversation`/`message` con `JOIN` para detectar conversaciones sin respuesta (excepción documentada, como `reminders`). El contenido de los mensajes sale hacia el proveedor del modelo: debe validarse por protección de datos. La bandeja filtra por `handler` y `handoff_pending`, pero no ordena las derivaciones primero (la paginación por cursor `(last_message_at, id)` lo impide sin cambiarla). Ver [agent.md](../modules/agent.md).

## ADR-015: Agendamiento por el agente con identidad verificada, `slot_id` firmado y estado por conversación

- **Estado:** aceptada (spec 30; el cambio de esquema fue autorizado por el responsable del proyecto).
- **Contexto:** el agente debe identificar pacientes y agendar citas por WhatsApp sin exponer datos de terceros, aunque alguien escriba un DNI ajeno o el modelo sea manipulado.
- **Decisión:**
  - Tabla `conversation_agent_context` (migración `0010`): paciente activo, nivel de identidad, intentos de verificación y contador de citas por día. Solo la escriben las herramientas.
  - **El DNI no es secreto:** agendar y consultar citas exigen identidad `verified` (WhatsApp coincidente o fecha de nacimiento). Tres fallos bloquean y derivan.
  - Las herramientas no reciben identificadores internos del modelo; el contexto lo fija el runtime. Los horarios se emiten con `slot_id` firmado (HMAC) ligado a conversación y paciente. Cada herramienta usa su propia sesión (el turno del modelo corre en otro hilo).
  - Las reglas viven en servicios (`PatientIdentificationService`, `BookingService`), no en el prompt; reutilizan `PersonService`, `PatientService`, `AppointmentService`, `AppointmentDetailService` y `ProcedureService` sin modificar sus reglas (solo se añadieron `PersonService.find_by_document`, `PatientService.find_by_person_id` y `ConversationService.relink_person`).
  - Las citas nacen `pending`. El personal agendable se define por rol/especialidad (`AGENT_BOOKABLE_*`) porque el modelo no relaciona procedimientos con personal; sin configuración no se ofrecen horarios.
  - Nuevo `SlotSearchService` en `availability` (aditivo).
- **Consecuencias:** como los servicios de citas confirman por separado, un fallo al crear un detalle cancela la cita en lugar de revertirla. Solo DNI. Cancelar y reprogramar quedan para una fase posterior. Ver [agent.md](../modules/agent.md).

## ADR-016: Cancelar y reprogramar por el agente editando la misma cita

- **Estado:** aceptada (spec 31; el cambio de esquema fue autorizado por el responsable del proyecto).
- **Contexto:** el paciente debe poder cancelar y mover sus citas por WhatsApp sin que se pierda historial ni se rompan los recordatorios.
- **Decisión:**
  - **Nada se elimina ni se crea:** cancelar usa `AppointmentService.set_status(cancelled)` y reprogramar usa `AppointmentService.update` sobre la misma cita (atómico: o se aplica completo o queda intacta). Se conserva el estado, también en citas `confirmed` (decisión del responsable).
  - Referencias firmadas `appointment_ref` (HMAC, ligadas a conversación y paciente) para que el modelo no maneje IDs de citas; el tipo de token forma parte de la firma. `find_available_slots` acepta `reschedule_ref` y excluye la propia cita del cálculo de ocupación (`SlotSearchService`, aditivo).
  - Anticipación mínima (`AGENT_CHANGE_MIN_NOTICE_MINUTES`, 60) y tope de cambios por conversación y día (columnas `changes_day`/`changes_today`, migración `0011`).
  - Por defecto se reprograma con el mismo profesional (continuidad).
- **Consecuencias:** una cita `confirmed` reprogramada queda confirmada sin revisión del personal y, si su recordatorio ya salió, no se vuelve a enviar. Sin campo para el motivo de cancelación ni notificación al personal (solo agenda, dashboard y logs). No se modificaron `AppointmentService`, `AppointmentDetailService` ni `ReminderService`. Ver [agent.md](../modules/agent.md).

## ADR-017: Origen de la cita, recordatorios cada hora y descarte de respuestas desactualizadas

- **Estado:** aceptada (spec 32; el responsable del proyecto pidió marcar el origen, lo que exige el cambio de esquema). Sustituye la programación diaria y la ventana de 12 h de ADR-013.
- **Contexto:** el personal no distinguía las citas agendadas por WhatsApp; había citas confirmadas que nunca se recordaban; el agente enviaba respuestas a mensajes ya superados y podía dejar sin responder los que llegaban durante un turno.
- **Decisión:**
  - Columna `appointment.source` (`staff`/`whatsapp`, migración `0012`), fijada por el código. Las citas de WhatsApp siguen naciendo `pending`.
  - Recordatorios cada hora de 07:00 a 20:00 con ventana de 24 h; un solo recordatorio por cita, de cualquier tipo.
  - El recordatorio no se copia a la bandeja (la llenaría de conversaciones sin actividad del paciente): el agente lo consulta al responder.
  - Las ráfagas se siguen resolviendo con `agent_job` en PostgreSQL (espera de 8 s y descarte de respuestas superadas). No se añade Valkey: no resolvería nada que la cola actual no cubra.
- **Consecuencias:** `agent` depende de `ReminderService` (solo lectura). Una respuesta descartada consume una llamada al modelo; como máximo se descarta una seguida.
