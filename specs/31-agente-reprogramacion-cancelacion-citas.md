# Spec 31: Agente conversacional — reprogramar y cancelar citas por WhatsApp

## 1. Objetivo

Permitir que un paciente **reprograme** o **cancele** sus citas escribiendo por WhatsApp, atendido por el agente de la spec 30, con el mismo nivel de seguridad que el agendamiento y sin romper los recordatorios (spec 28) ni el control de responsable (spec 29).

Las dos operaciones son más delicadas que agendar: cancelar libera una cita y reprogramar mueve el horario de una cita vigente. **Nada se elimina:** cancelar solo cambia el estado a `cancelled` y reprogramar edita la fecha y hora de la misma cita. Por eso esta spec prioriza: identidad verificada, confirmación explícita, atomicidad y trazabilidad.

**Dependencias:** spec 29 (cola, derivación, responsable), spec 30 (identificación, `slot_id`, `BookingService`, herramientas) y spec 28 (recordatorios). No reimplementa nada de ellas.

## 2. Alcance

### Incluido
- Consultar las citas próximas del paciente para elegir cuál cambiar (extiende `list_my_appointments`).
- **Cancelar** una cita `pending` o `confirmed` (§5.1).
- **Reprogramar** una cita `pending` o `confirmed` a un horario libre real (§5.2).
- Referencias firmadas a citas (`appointment_ref`) para que el modelo no maneje IDs de citas (§6.2).
- Políticas de anticipación y límites (§7), mensajes y derivación a personal (§8).
- Cambios al prompt, herramientas, estado de la conversación, pruebas y documentación.

### Fuera de alcance (se derivan a personal)
- Cambiar de procedimiento, de profesional elegido a mano o de paciente en una cita existente.
- Citas `completed` o `cancelled`, o ya iniciadas.
- Reembolsos, penalidades o cobros por cancelación.
- Cancelar o reprogramar varias citas en un solo mensaje (se hace una a la vez).
- Reactivar una cita cancelada (se agenda una nueva).
- Notificaciones al personal (§9, decisión pendiente).
- Cambiar el comportamiento de `AppointmentService`, `AppointmentDetailService`, recordatorios o disponibilidad.

## 3. Estado actual analizado

| Pieza | Qué ofrece hoy | Implicación para esta spec |
|---|---|---|
| `AppointmentService.set_status` | `pending`/`confirmed` → `cancelled` permitido. `completed` y `cancelled` son finales (`ALLOWED_TRANSITIONS`) | Cancelar usa este método sin cambios |
| `AppointmentService.update` | Cambia horario y/o profesional de una cita `pending`/`confirmed`, revalidando disponibilidad y solapamiento **excluyendo la propia cita**, con bloqueo de fila; **no cambia el estado** | Reprogramar una cita `pending` usa este método |
| Matriz de transiciones | **No existe `confirmed` → `pending`**; `update` no toca el estado | Reprogramar **edita la misma cita y conserva su estado** (decisión del responsable): no hay que cambiar el estado ni crear registros |
| Recordatorios (spec 28) | Solo citas `confirmed`; **un recordatorio por cita** (`UNIQUE appointment_id + reminder_type`); el worker **revalida al enviar** y marca `skipped` lo que ya no procede | Cancelar: el recordatorio pendiente se omite solo. Reprogramar en el mismo registro: la cita no se vuelve a recordar |
| `BookingService` / tools (spec 30) | `book`, `find_slots`, `list_appointments`; tokens `slot_id` firmados; contexto por conversación con identidad `verified` | Se extienden, no se duplican |
| `conversation_agent_context` | `identity_status`, intentos de verificación, contador de citas por día | Se agrega un contador de cambios (§8.2) |
| Spec 30 | Declara cancelar y reprogramar **fuera de alcance** y el prompt dice «deriva con `out_of_scope`» | Ese texto se reemplaza por este flujo |

## 4. Reglas de seguridad (heredadas y reforzadas)

1. **Identidad `verified` obligatoria** (spec 30 §5.1) para listar, cancelar y reprogramar. Sin verificación: `patient_required`.
2. **El modelo nunca maneja IDs de citas.** `list_my_appointments` devuelve un `appointment_ref` firmado (HMAC, ligado a conversación + paciente + cita, vence en 15 min). Las herramientas de cambio solo aceptan esas referencias. Así el modelo no puede tocar la cita de otro paciente ni una cita inventada.
3. **Confirmación explícita** del usuario (`user_confirmed=true`) antes de cancelar o reprogramar, tras un resumen («Voy a cancelar tu cita del martes 2/12 a las 3:30 p. m. ¿Confirmas?»).
4. **Revalidación en código** al ejecutar: la cita sigue perteneciendo al paciente, sigue `pending`/`confirmed`, empieza en el futuro y cumple la anticipación mínima. El estado puede haber cambiado desde que se listó (p. ej. el personal la completó o canceló).
5. **Idempotencia:** repetir «sí» o un mensaje duplicado de Meta no cancela dos veces ni reprograma dos veces (§6.4).
6. **Límite de cambios** por conversación y día (§7) para frenar abuso y bucles.
7. Los datos de las respuestas siguen siendo mínimos: fecha, hora, estado traducido. Sin DNI, teléfono, nombres de profesionales ni IDs.
8. **Sin datos personales en logs.** Se registran `appointment_id` y `conversation_id` (identificadores técnicos), nunca contenido ni datos del paciente.

## 5. Flujos

### 5.1 Cancelar

```
Usuario: "quiero cancelar mi cita"
   │
   ▼
¿Paciente verificado? ── no ──▶ flujo de identificación de la spec 30
   │ sí
   ▼
list_my_appointments ──▶ 0 citas: "No tienes citas próximas" (ofrece agendar)
   │                  ──▶ 1 cita: la propone  /  varias: muestra hasta 5 y pregunta cuál
   ▼
Resumen + "¿Confirmas que quieres cancelarla?"
   │ sí explícito
   ▼
cancel_appointment(appointment_ref, user_confirmed=true, reason?)
   ├─ cancelled ──▶ "Tu cita quedó cancelada. ¿Quieres agendar otra?"
   ├─ already_cancelled ──▶ mismo mensaje (idempotente)
   ├─ too_late / not_changeable ──▶ explica y deriva a personal
   └─ error ──▶ deriva (agent_error)
```

- `reason` es el motivo en palabras del usuario (opcional). **No hay campo para guardarlo** en `appointment`: queda solo en el log estructurado como longitud/presencia, no como texto (§4.8). Ver decisión pendiente 3.
- La cita pasa a `cancelled` con `AppointmentService.set_status`. El horario queda libre de inmediato (las citas canceladas no bloquean agenda).
- El recordatorio pendiente de esa cita se omite solo (el worker revalida: ya no está `confirmed`).

### 5.2 Reprogramar

```
Usuario: "necesito cambiar mi cita"
   ▼
(verificado) → list_my_appointments → elegir cuál
   ▼
"¿Para qué día te gustaría moverla?"
   ▼
find_available_slots(date_from, ..., reschedule_ref=<appointment_ref>)
   │   · misma duración y procedimientos que la cita actual
   │   · la propia cita NO bloquea su hueco (puede moverse 30 min)
   │   · por defecto, mismo profesional (continuidad); any_professional=true amplía
   ▼
Opciones con slot_id (hasta 5)  →  el usuario elige
   ▼
Resumen: "De: martes 2/12 3:30 p. m.  →  A: jueves 4/12 10:00 a. m. ¿Confirmas?"
   │ sí explícito
   ▼
reschedule_appointment(appointment_ref, slot_id, user_confirmed=true)
   ├─ rescheduled ──▶ informa el resultado (ver estados abajo)
   ├─ slot_taken / slot_expired ──▶ vuelve a buscar y ofrece otros; la cita original NO se toca
   ├─ too_late / not_changeable ──▶ explica y deriva
   └─ error ──▶ la cita original sigue intacta; deriva (agent_error)
```

**Qué pasa con el estado (decisión del responsable):** reprogramar es **editar la misma cita**. No se crea una cita nueva ni se elimina nada; se usa `AppointmentService.update` (cambia `starts_at`/`ends_at` y, si el paciente lo pidió con `any_professional`, el profesional), que revalida disponibilidad y solapamiento excluyendo la propia cita, con bloqueo de fila y de forma atómica.

| Cita | Qué cambia | Estado después |
|---|---|---|
| `pending` | Fecha y hora (y profesional si aplica) | Sigue `pending` |
| `confirmed` | Fecha y hora (y profesional si aplica) | Sigue `confirmed` |
| `cancelled` / `completed` | Nada | `not_changeable` |

Los procedimientos (`appointment_detail`) no cambian: la cita conserva la misma duración, y `update` verifica que sigan cabiendo.

Mensaje al usuario: «Tu cita quedó reprogramada para el jueves 4/12 a las 10:00 a. m.». Si era `confirmed` se mantiene como está; si era `pending` se recuerda que sigue pendiente de confirmación por el equipo.

**Atomicidad:** al ser una sola actualización, o se aplica el cambio completo o la cita queda exactamente como estaba (`slot_taken`, error técnico, etc.). Antes de actualizar se revalidan la cita (pertenece al paciente, `pending`/`confirmed`, futura, anticipación mínima) y las reglas de la spec 30 para el horario nuevo, **excluyendo la propia cita**.

### 5.3 Cuando no se puede resolver por WhatsApp
Se deriva a personal (`request_human_handoff`) con `out_of_scope` o `other`: cita ya iniciada/completada, política de anticipación incumplida, cambio de procedimiento o profesional, petición de reembolso, error técnico repetido, o usuario que insiste en hablar con una persona (`user_requested_human`).

## 6. Herramientas y servicios

### 6.1 Cambios en herramientas de la spec 30

| Herramienta | Cambio |
|---|---|
| `list_my_appointments` | Cada cita incluye `appointment_ref` (firmado) además de fecha, día, hora y estado traducido. Hasta 5 |
| `find_available_slots` | Nuevos parámetros opcionales `reschedule_ref: str = ""` y `any_professional: bool = False` |
| `book_appointment` | **Rechaza** tokens emitidos para reprogramar (`slot_invalid`): un `slot_id` de reprogramación solo sirve en `reschedule_appointment` |

### 6.2 Herramientas nuevas

| Herramienta | Argumentos | Qué hace |
|---|---|---|
| `cancel_appointment` | `appointment_ref: str`, `user_confirmed: bool`, `reason: str = ""` | §5.1 |
| `reschedule_appointment` | `appointment_ref: str`, `slot_id: str`, `user_confirmed: bool` | §5.2 |

Mismas convenciones de la spec 30 §6.1: argumentos primitivos, contexto de conversación inyectado por el runtime (no es argumento del modelo), resultado uniforme `{ok, code, data, message_for_model}`, errores traducidos a códigos, una sesión y transacción por llamada, `agent.tool_called` sin argumentos con datos personales.

### 6.3 Tokens firmados

Se reutiliza `slot_token` con un campo opcional `appointment_id`:
- `appointment_ref`: token con `conversation_id`, `patient_id`, `appointment_id`, `starts_at` (de la cita) y vencimiento.
- `slot_id` de reprogramación: el token de horario de la spec 30 más el `appointment_id` al que pertenece. `reschedule_appointment` exige que coincida con el `appointment_ref`.

### 6.4 Servicio

`BookingService` (o un `AppointmentChangeService` en `agent/services/` si crece) agrega `cancel(...)`, `reschedule(...)` y la resolución de referencias. Reutiliza `AppointmentService`, `AppointmentDetailService` y `SlotSearchService`; **no modifica** esos servicios.

Códigos de resultado (lista cerrada):

| Código | Significado | Qué hace el agente |
|---|---|---|
| `cancelled` / `rescheduled` | Éxito | Confirma con fecha y hora locales |
| `already_cancelled` | La cita ya estaba cancelada (repetición) | Responde como éxito |
| `confirmation_required` | Falta `user_confirmed` | Resume y pide confirmación |
| `ref_invalid` / `ref_expired` | Referencia alterada, de otra conversación/paciente o vencida | Vuelve a listar |
| `not_changeable` | La cita ya no está `pending`/`confirmed` o ya empezó | Explica y deriva |
| `too_late` | Dentro de la anticipación mínima (§7) | Explica y deriva a personal |
| `slot_taken` / `slot_expired` / `slot_invalid` | Problema con el horario nuevo | Busca de nuevo; la original no se toca |
| `change_limit` | Tope diario de cambios | Deriva (`out_of_scope`) |
| `patient_required` | Sin paciente verificado | Identificación (spec 30) |
| `no_slots` | Sin horarios en el rango | Ofrece otro día o ampliar profesional |
| `booking_failed` | Error al reprogramar (sin cambios en la original) | Deriva (`other`) |

**Idempotencia:** cancelar una cita ya cancelada devuelve `already_cancelled`. Reprogramar con una cita que ya no está `pending`/`confirmed` devuelve `not_changeable`. Un mismo mensaje de Meta nunca se procesa dos veces (spec 29), y repetir el mismo horario sobre la misma cita no cambia nada: `AppointmentService.update` es atómico y revalida bajo bloqueo del profesional.

## 7. Políticas y límites (configurables)

| Regla | Variable | Defecto | Efecto |
|---|---|---|---|
| Anticipación mínima para cambiar | `AGENT_CHANGE_MIN_NOTICE_MINUTES` | 60 | Si faltan menos minutos para la cita: `too_late` y deriva a personal. Cubre también las citas ya iniciadas |
| Cambios por conversación y día | `AGENT_MAX_CHANGES_PER_DAY` | 3 | Cancelaciones + reprogramaciones. Al superarlo: `change_limit` |
| Reglas del horario nuevo | las de la spec 30 §10 (anticipación mínima, horizonte, una cita por día, tope de citas activas) | — | Se aplican al horario nuevo, excluyendo la cita que se mueve |
| Vigencia del `appointment_ref` | `AGENT_SLOT_TTL_MINUTES` | 15 | Reutiliza la de los `slot_id` |

Reprogramar no tiene tope propio de veces por cita en esta versión (ver decisión pendiente 5).

## 8. Datos, prompt y archivos

### 8.1 Prompt (`BOOKING_SECTION`)
Reemplazar «No puedes cancelar ni reprogramar citas: deriva con el motivo out_of_scope» por un bloque con el flujo de §5: listar → elegir → (día y horarios si reprograma) → resumen → confirmación explícita → herramienta → informar. Reglas: una cita a la vez; no cambiar el estado de la cita al reprogramar (una `confirmed` sigue `confirmed`; una `pending` sigue pendiente de confirmación); copiar `appointment_ref` y `slot_id` exactamente; si una herramienta responde `too_late`, `not_changeable` o `change_limit`, explicar con amabilidad y derivar.

### 8.2 Estado de la conversación — **cambio de base de datos propuesto, requiere autorización**
Tabla `conversation_agent_context` (migración `0011`, aditiva):

| Campo | Tipo | Detalle |
|---|---|---|
| `changes_day` | `Date` NULL | Día (zona `APP_TIMEZONE`) del contador |
| `changes_today` | `Integer` NOT NULL, default 0, `CHECK >= 0` | Cancelaciones y reprogramaciones hoy |

No se agregan campos a `appointment` (ver decisión pendiente 3).

### 8.3 Archivos (orientativo)
- `agent/services/slot_token.py`: campo opcional `appointment_id`.
- `agent/services/booking_service.py` (o `appointment_change_service.py`): `cancel`, `reschedule`, resolución de referencias, exclusión de la cita propia en las reglas.
- `availability/slot_search_service.py`: parámetro opcional para excluir una cita del cálculo de ocupación (`exclude_appointment_id`), aditivo.
- `agent/tools/appointment_tools.py`: dos herramientas nuevas y los cambios de §6.1.
- `agent/runtime/prompts.py`, `core/config.py`, `.env.example`, migración `0011`, `docs/modules/agent.md`.

## 9. Visibilidad para el personal

El personal ve el cambio en la agenda y el dashboard (la cita aparece `cancelled`, o con su nuevo horario). **No existe hoy un mecanismo de notificación** al personal; esta spec no lo crea. Como una cita `confirmed` reprogramada sigue `confirmed` sin revisión, la trazabilidad depende de los logs estructurados `agent.appointment_cancelled` y `agent.appointment_rescheduled` (con `appointment_id` y `conversation_id`). Ver decisión pendiente 4.

## 10. Pruebas

Deterministas, sin modelo real (servicios y herramientas), más un caso con Strands y modelo falso.

**Cancelar**
- Cancela una cita `pending` y una `confirmed` del paciente verificado; el estado queda `cancelled` y el horario vuelve a ofrecerse.
- Sin `user_confirmed` no cancela (`confirmation_required`).
- Repetir la cancelación devuelve `already_cancelled` sin error.
- Cita ya `completed`/`cancelled` o ya iniciada: `not_changeable`. Dentro de la anticipación: `too_late`.
- El recordatorio pendiente de una cita cancelada termina `skipped` (integración con la spec 28).

**Reprogramar**
- `pending`: mismo registro, nuevo horario, sigue `pending`, mismos detalles.
- `confirmed`: mismo registro, nuevo horario, **sigue `confirmed`**; no se crea ninguna cita nueva ni se cancela la original.
- Mover 30 min dentro del propio hueco funciona (la cita propia no se bloquea a sí misma).
- Horario ocupado por otro entre la búsqueda y la confirmación: `slot_taken`, original intacta.
- Un error al actualizar deja la cita exactamente como estaba (mismo horario, estado y detalles); no se crea ningún registro nuevo y no se elimina ninguno.
- Mismo profesional por defecto; `any_professional` amplía; un profesional no agendable se ignora.
- Reglas de la spec 30 aplican al horario nuevo, excluyendo la cita que se mueve (no choca con «una cita por día» ni con el tope de citas activas por sí misma).
- Repetir el mismo mensaje no crea una segunda cita ni reprograma dos veces.

**Seguridad**
- `appointment_ref` alterado, de otra conversación, de otro paciente o vencido → rechazado.
- Un `slot_id` de `book_appointment` no sirve en `reschedule_appointment`, y uno de reprogramación no sirve en `book_appointment`.
- El `slot_id` de reprogramación de una cita no sirve con el `appointment_ref` de otra.
- Las herramientas no exponen `patient_id`, `appointment_id`, `conversation_id` ni `staff_member_id` como argumentos.
- Sin paciente verificado nada se lista, cancela ni reprograma; bloqueo de verificación (spec 30) deriva.
- Tope diario de cambios (`change_limit`); ningún log contiene datos personales ni texto del usuario.
- Resultados sin DNI, teléfono, nombres de profesionales ni IDs.

**Integración con las specs 29 y 30**
- Si el personal toma la conversación mientras el modelo trabaja, la respuesta se descarta (spec 29); una operación ya ejecutada queda registrada.
- Un caso extremo a extremo con Strands y modelo falso: listar → confirmar → cancelar.

## 11. Decisiones pendientes (necesitan respuesta del responsable del proyecto)

1. ~~**Reprogramar citas `confirmed`**~~ **Resuelta:** reprogramar **edita la misma cita** (también las `confirmed`) y conserva su estado; cancelar solo cambia el estado. No se crean ni se eliminan registros. Consecuencia aceptada: el horario nuevo de una cita `confirmed` sigue «confirmado» sin revisión del personal, y si el recordatorio de esa cita ya se envió con el horario anterior no se vuelve a enviar (un recordatorio por cita, spec 28).
2. **Profesional:** ¿mantener el mismo profesional por defecto (propuesto) o permitir cualquiera?
3. **Motivo de cancelación:** no hay campo en `appointment`. Opciones: solo log sin texto (propuesto), campo nuevo `appointment.cancellation_reason`, o anexarlo a `reason` (afecta el texto de los recordatorios).
4. **Aviso al personal** de cancelaciones y reprogramaciones: ¿basta con agenda, dashboard y logs (propuesto) o se necesita una notificación (nueva spec)?
5. **Límite de reprogramaciones por cita:** ninguno en esta versión (solo el tope diario por conversación). ¿Se quiere uno?
6. **Anticipación mínima:** 60 minutos (propuesto). Algunas clínicas exigen 24 h para cancelar sin penalidad; si aplica una política distinta (o distinta para `confirmed` y `pending`), indicarla.
7. **Autorización** del cambio de base de datos de §8.2 (dos columnas en `conversation_agent_context`, migración `0011`).

## 12. Criterios de aceptación

1. Un paciente verificado puede cancelar una cita próxima por WhatsApp, y el horario queda libre de inmediato.
2. Un paciente verificado puede reprogramar a un horario libre real; la cita nunca queda sin horario: o se aplica el cambio completo o la cita original queda intacta.
3. **Nada se elimina:** cancelar solo cambia el estado a `cancelled` y reprogramar edita la fecha y hora de la misma cita (mismo registro, mismo estado, mismos detalles). El historial de la cita se conserva.
4. El recordatorio de una cita cancelada no se envía. Una cita reprogramada conserva su recordatorio: si aún no se envió, se arma con la fecha y hora vigentes.
5. Ninguna operación se ejecuta sin identidad verificada ni confirmación explícita; el modelo no puede tocar la cita de otro paciente ni citas inexistentes.
6. Mensajes repetidos o confirmaciones duplicadas no cancelan ni reprograman dos veces.
7. Los casos fuera de política (muy cerca de la hora, cita iniciada, cambio de procedimiento o profesional, tope diario) se derivan a personal con su motivo visible.
8. No se modificaron `AppointmentService`, `AppointmentDetailService`, `ReminderService` ni la disponibilidad; no se duplicó su lógica.
9. Sin datos personales en logs; trazabilidad `agent.appointment_cancelled` y `agent.appointment_rescheduled`.
10. Cambios de base de datos autorizados, migrados y documentados.

## 13. Entregables

- Resumen de la arquitectura implementada (tokens, servicio, herramientas, estado).
- Archivos creados y modificados.
- Migración Alembic y documentación actualizada (`docs/modules/agent.md`, `specs/30` si cambia su alcance).
- Variables nuevas en `.env.example`.
- Prompt actualizado.
- Pruebas implementadas y resultados, y guion de pruebas manuales con un modelo real.
- Decisiones técnicas y justificación (ADR).

## 14. Instrucción final para el agente

Antes de escribir código: aplicar el protocolo de `specs/README.md`, confirmar que las **specs 29 y 30 están implementadas**, presentar al usuario las decisiones pendientes de §11 (en especial la 1, la 3 y la 7) y la lista de archivos relacionados, y **pedir autorización para el cambio de §8.2**. Reutilizar `AppointmentService`, `AppointmentDetailService` y `SlotSearchService` sin modificarlos; no mover reglas al prompt y no ampliar el alcance (cambio de procedimiento, cobros, notificaciones) sin autorización.
