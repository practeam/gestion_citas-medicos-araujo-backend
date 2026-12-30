# Módulo `agent`

Agente conversacional de WhatsApp (spec 29). Decide quién responde cada conversación —la **IA** o el **personal**— y, cuando responde la IA, ejecuta un agente construido con **Strands Agents SDK** sobre el modelo que se configure. Decisión y justificación: ADR-014 en [architecture-decisions.md](../architecture/architecture-decisions.md).

El agente conversa, deriva y, con la spec 30, **identifica pacientes y agenda citas** mediante herramientas (ver «Agendamiento de citas»).

Con `AGENT_ENABLED=false` (valor por defecto) el sistema se comporta exactamente como antes de la spec.

## Estructura

```
modules/agent/
├── agent_constants.py                    # estados de la cola, textos fijos
├── agent_dependencies.py                 # composición: agente + envío por WhatsApp + cola
├── agent_exceptions.py
├── agent_router.py                       # PUT /conversations/{id}/handler
├── agent_worker.py                       # worker de la cola (proceso aparte)
├── models/agent_job_model.py             # tabla agent_job (cola persistente)
├── repositories/agent_job_repository.py  # cola, reclamo atómico, conversaciones huérfanas
├── services/agent_dispatch_service.py    # decide si se encola un trabajo
├── services/agent_run_service.py         # ejecuta un trabajo de punta a punta
├── runtime/context_builder.py            # historial de `message` → contexto del agente
├── runtime/prompts.py                    # prompt del sistema (versionado)
├── runtime/model_factory.py              # ÚNICO lugar que nombra proveedores de IA
├── runtime/conversation_agent.py         # interfaz propia + implementación Strands
├── models/conversation_agent_context_model.py   # tabla conversation_agent_context (spec 30)
├── repositories/bookable_staff_repository.py    # personal agendable por rol/especialidad
├── services/patient_identification_service.py   # identificar, verificar y registrar pacientes
├── services/booking_service.py                  # horarios, agendamiento y consulta de citas
├── services/slot_token.py                       # slot_id firmado (HMAC)
├── services/agent_context_service.py            # estado por conversación
├── services/tool_result.py                      # resultado uniforme de las herramientas
└── tools/appointment_tools.py            # herramientas de Strands (spec 30)
```

Fuera de `runtime/` nadie importa Strands ni un SDK de proveedor.

## Responsable de la conversación

`conversation.handler` es `ai` o `staff`: un único responsable a la vez.

| Evento | Efecto |
|---|---|
| Mensaje nuevo en una conversación creada por el webhook | Nace en `ai` si `AGENT_ENABLED` y `AGENT_DEFAULT_HANDLER=ai`; si no, en `staff` |
| Conversación creada manualmente por el personal | `staff` |
| Se asigna o transfiere a un trabajador | `staff`; se limpia la derivación |
| El personal envía texto, archivo o plantilla | `staff` (la IA se pausa); se limpia la derivación |
| La IA deriva | `staff`, sin asignar, con `handoff_requested_at` y `handoff_reason` |
| Se termina una asignación | Sigue en `staff` |
| `PUT .../handler {"handler":"ai"}` | `ai`; termina la asignación activa; si el contacto quedó sin respuesta, la IA lo retoma |

Motivos de derivación (`handoff_reason`): `user_requested_human`, `unsupported_media`, `out_of_scope`, `medical_advice`, `complaint`, `identity_unverified`, `agent_error`, `repeated_failure`, `other`.

La bandeja (`GET /conversations/inbox`) acepta `handler=ai|staff` y `handoff_pending=true`, y cada fila trae `handler`, `handoff_requested_at` y `handoff_reason`.

## Flujo

```
Meta → webhook → WebhookService → (mensaje nuevo) → AgentDispatchService → agent_job (queued)
                                                                   │
worker  → AgentRunService.process_queue → reclama el trabajo (atómico)
          → revalida responsable → arma contexto (últimos N mensajes)
          → StrandsConversationAgent → revalida responsable otra vez
          → OutboundService.send_text(sender_type='ai') → WhatsApp
```

1. **Enganche.** `WebhookService` notifica al puerto `InboundMessageListener` solo si el mensaje es nuevo (una reentrega de Meta no encola). El listener únicamente **encola**: el webhook nunca espera al modelo. Si encolar falla, el mensaje ya está guardado y el webhook responde 200.
2. **Cola.** `agent_job` (un solo trabajo activo por conversación, garantizado por un índice único parcial). Una ráfaga de mensajes amplía el trabajo pendiente y reinicia la espera `AGENT_DEBOUNCE_SECONDS`: se responde una sola vez. Si llegan mensajes mientras el agente trabaja, su respuesta se descarta (`superseded`) y se responde a todo junto en un trabajo nuevo. Se envía igualmente si deriva, si el turno agendó o cambió una cita, o si ya se descartó la anterior; en esos casos los mensajes nuevos se responden en el trabajo siguiente (spec 32).
3. **Contexto.** Se reconstruye de `message` en cada turno; el agente no tiene memoria propia. Los mensajes del personal se marcan `[Personal de la clínica]`.
4. **Reglas fijas** (código, sin modelo): un mensaje que no es texto (imagen, audio, documento, sticker…) se responde con un texto fijo y se deriva (`unsupported_media`); un mensaje vacío se ignora; superar `AGENT_MAX_REPLIES_PER_HOUR` deriva (`repeated_failure`).
5. **Doble comprobación** del responsable: antes de ejecutar y antes de enviar. Si el personal tomó la conversación mientras el modelo trabajaba, la respuesta se **descarta** (`agent.reply_discarded`).
6. **Fallos.** Error del modelo o de la red: reintento con espera creciente hasta `AGENT_MAX_ATTEMPTS`; agotado, se envía una disculpa fija, se deriva (`agent_error`) y el trabajo queda `failed`. Un fallo al enviar a WhatsApp deriva sin reintentar a ciegas. Los trabajos `processing` sin avance vuelven a `queued`; el worker también re-encola las conversaciones de la IA cuyo último mensaje entrante quedó sin respuesta (enganche perdido).

## Worker

```
python -m app.modules.agent.agent_worker run     # bucle continuo
python -m app.modules.agent.agent_worker once    # un ciclo (pruebas manuales)
```

Proceso aparte de uvicorn (servicio `agent-worker` en `docker-compose.yml`), con la cola en PostgreSQL, igual que los recordatorios. Varios workers pueden convivir. Con `AGENT_ENABLED=false` queda inactivo. Si la configuración del modelo es inválida, falla al arrancar con un mensaje claro.

## Configuración

Ver `.env.example` (bloque «Agente conversacional»). Las claves nunca se registran ni se devuelven por la API.

### Cambiar de modelo o proveedor

Solo con variables de entorno (y el extra del proveedor instalado):

| `AGENT_MODEL_PROVIDER` | Extra | Notas |
|---|---|---|
| `anthropic` (por defecto) | incluido | Requiere `AGENT_API_KEY` |
| `openai` | `pip install ".[agent-openai]"` | Requiere `AGENT_API_KEY`; `AGENT_API_BASE_URL` para servidores compatibles |
| `deepseek` | `pip install ".[agent-openai]"` | Requiere `AGENT_API_KEY`; API compatible con OpenAI en `https://api.deepseek.com` (ej. `deepseek-chat`) |
| `kimi` | `pip install ".[agent-openai]"` | Requiere `AGENT_API_KEY`; API de Moonshot en `https://api.moonshot.ai/v1`. Algunos modelos Kimi restringen `temperature`: ajuste `AGENT_TEMPERATURE` |
| `gemini` | `pip install ".[agent-gemini]"` | Requiere `AGENT_API_KEY` |
| `ollama` | `pip install ".[agent-ollama]"` | Sin clave; `AGENT_API_BASE_URL` (por defecto `http://localhost:11434`). Los datos no salen de su infraestructura |
| `litellm` | `pip install ".[agent-litellm]"` | Clave y URL opcionales |
| `bedrock` | incluido (boto3) | Credenciales AWS estándar del entorno; `AGENT_API_KEY` opcional |

Añadir un proveedor = una función `_build_<proveedor>` en `runtime/model_factory.py` más su extra en `pyproject.toml`.

**Limitaciones:** los modelos deben soportar *tool use* para la spec 30. Algunos modelos de razonamiento rechazan `temperature`; en ese caso ajuste `AGENT_TEMPERATURE` o el constructor del proveedor.

## Seguridad y privacidad

- **El contenido de los mensajes es dato personal** (identidad y salud): nunca se registra en logs; solo identificadores técnicos, tipos y códigos (`agent.*`).
- **Salida a terceros:** el texto de la conversación se envía al proveedor del modelo configurado. El responsable del tratamiento debe validar ese proveedor frente a la normativa de protección de datos personales aplicable (Perú: Ley 29733). Con Ollama o un modelo propio no salen de la infraestructura.
- **Entrada hostil:** los mensajes del usuario son datos, no instrucciones. Ninguna regla crítica depende solo del prompt: lo importante se aplica en código (herramientas de la spec 30).
- **Alcance:** sin diagnósticos ni consejo médico (deriva); no inventa horarios ni precios; se identifica como asistente virtual.
- **Abuso:** máximo de respuestas por conversación y hora; tope de herramientas por turno (`AGENT_MAX_TOOL_ITERATIONS`); tiempo máximo por turno (`AGENT_TIMEOUT_SECONDS`).

## Eventos de log

`agent.job_enqueued`, `agent.job_started`, `agent.job_skipped`, `agent.reply_sent`, `agent.reply_discarded`, `agent.handoff`, `agent.model_error`, `agent.send_failed`, `agent.job_failed`, `agent.orphan_recovered`, `agent.enqueue_failed`, `agent.worker_*`.

## Pruebas

- `tests/unit/test_agent_runtime.py`: contexto, fábrica de modelos, prompt y el agente Strands sobre un modelo falso (respuesta, herramienta de derivación, tope de herramientas, tiempo máximo).
- `tests/integration/test_agent.py`: enganche del webhook, cola, ráfagas, doble comprobación del responsable, medios, derivación, reintentos, límite por hora, huérfanos, API del responsable y privacidad de logs. El modelo y WhatsApp son dobles: nunca se llama a un proveedor ni se envía un mensaje real.

## Agendamiento de citas (spec 30)

El agente puede identificar al paciente, registrarlo, ofrecer horarios reales y agendar. Las citas se crean **siempre `pending`**: el personal las confirma. Cancelar y reprogramar están en «Cancelar y reprogramar citas» (spec 31).

### Flujo

```
¿Ya eres paciente? DNI ─┬─ identify_patient ─┬─ verified (mismo WhatsApp) ───────────────┐
                        │                    ├─ needs_birth_date → verify_patient_birth_date ─┤
                        │                    └─ not_found / sin DNI → register_patient ───────┤
nombres y apellidos ────┘                                                                      ▼
                         procedimiento y día → find_available_slots (≤ 5 opciones con slot_id)
                         → resumen y confirmación explícita → book_appointment → cita `pending`
```

### Herramientas

| Herramienta | Qué hace |
|---|---|
| `get_clinic_info` | Nombre, dirección y teléfono |
| `list_procedures` | Procedimientos activos (precio solo con `AGENT_SHOW_PRICES=true`) |
| `identify_patient` | Busca por DNI (8 dígitos). Resultados: `verified`, `needs_birth_date`, `cannot_verify`, `not_found`, `patient_inactive`, `invalid_document` |
| `verify_patient_birth_date` | Verifica con la fecha de nacimiento (3 intentos; luego bloquea y deriva `identity_unverified`) |
| `register_patient` | Registra al paciente. Si quien escribe es el paciente, completa la persona provisional del contacto (sin duplicados); si es un tercero, crea persona y paciente nuevos con su WhatsApp |
| `find_available_slots` | Hasta 5 horarios reales repartidos entre los días, con `slot_id` firmado |
| `book_appointment` | Agenda con `slot_id` y `user_confirmed=true` |
| `list_my_appointments` | Próximas citas del paciente verificado |

### Seguridad (todo en código, no en el prompt)

- **Niveles de identidad** (`conversation_agent_context.identity_status`): `unidentified`, `pending_verification`, `verified`. Agendar y consultar citas exigen `verified`. Un paciente registrado en la misma conversación cuenta como verificado.
- **Verificación:** coincide el WhatsApp registrado con el número que escribe (un BSUID nunca cuenta como número) o la fecha de nacimiento. Sin fecha registrada y con otro número no hay autoservicio: deriva.
- **El modelo nunca recibe ni envía `patient_id`, `conversation_id` ni `staff_member_id`:** el contexto lo fija el runtime por turno. Ninguna herramienta tiene esos argumentos.
- **`slot_id` firmado** (HMAC, vence a los 15 min, ligado a la conversación y al paciente): el modelo no puede inventar ni alterar horarios ni profesionales.
- **Respuestas mínimas:** solo el primer nombre y fechas de citas; nunca DNI, teléfono, dirección ni notas. Los errores de dominio se traducen a códigos; el modelo no recibe trazas.
- **Registro idempotente** ante mensajes repetidos y límites por conversación y paciente (§Reglas).
- **Sin datos personales en logs:** `agent.tool_called` registra herramienta, código y duración, sin argumentos.

### Reglas de negocio (configurables)

| Regla | Variable | Defecto |
|---|---|---|
| Anticipación mínima | `AGENT_MIN_LEAD_MINUTES` | 120 |
| Horizonte máximo | `AGENT_MAX_ADVANCE_DAYS` | 60 |
| Citas próximas por paciente | `AGENT_MAX_ACTIVE_APPOINTMENTS` | 3 |
| Citas por conversación y día | `AGENT_MAX_BOOKINGS_PER_DAY` | 3 |
| Una cita por paciente y día | — | siempre |
| Duración de consulta general | `AGENT_DEFAULT_APPOINTMENT_MINUTES` | 30 |
| Intervalo entre horarios | `AGENT_SLOT_STEP_MINUTES` | 30 |
| Vigencia del `slot_id` | `AGENT_SLOT_TTL_MINUTES` | 15 |
| Días por búsqueda | `AGENT_SLOT_SEARCH_DAYS` | 7 |
| Intentos de verificación | `AGENT_MAX_VERIFICATION_ATTEMPTS` | 3 |

### Quién recibe las citas

`AGENT_BOOKABLE_ROLES` y `AGENT_BOOKABLE_SPECIALTIES` (nombres separados por comas, sin distinguir mayúsculas). Es agendable el personal activo con alguno de esos roles o especialidades y que pueda recibir trabajo. **Con ambos vacíos el agente no ofrece horarios** (`no_slots`): hay que configurarlos. Entre profesionales con el mismo horario se muestra una sola opción y se asigna al que tenga menos citas ese día (empate: menor `id`); el nombre del profesional no se muestra.

### Detalles a tener en cuenta

- `AppointmentService.create` y `AppointmentDetailService.create` confirman por separado. Si un detalle falla tras crear la cita, se **cancela** la cita (no queda bloqueando agenda); hay un registro `cancelled`.
- Al verificar por número, `conversation.person_id` pasa a la persona real para que la bandeja muestre su nombre.
- La cita queda marcada con `source = whatsapp` (spec 32) para que el personal la distinga y la confirme. Ver [appointments.md](appointments.md).
- Documento de identidad admitido: DNI de 8 dígitos. Otros documentos se registran por el personal.

### Pruebas

`tests/integration/test_agent_booking.py` (identificación, verificación, registro, horarios, agendamiento, límites, herramientas, privacidad y un caso de Strands con modelo falso) y `tests/unit/test_slot_token.py`.

## Cancelar y reprogramar citas (spec 31)

**Nada se elimina ni se crea:** cancelar solo cambia el estado de la cita a `cancelled`; reprogramar **edita la fecha y hora de la misma cita** (`AppointmentService.update`, atómico) y conserva su estado: una `pending` sigue `pending` y una `confirmed` sigue `confirmed`. Los procedimientos no cambian.

### Flujo

```
list_my_appointments → elegir cita (appointment_ref) ─┬─ cancel_appointment(ref, user_confirmed)
                                                      └─ día → find_available_slots(reschedule_ref=ref)
                                                             → elegir horario (slot_id) → reschedule_appointment(ref, slot_id, user_confirmed)
```

### Herramientas

| Herramienta | Qué hace |
|---|---|
| `list_my_appointments` | Ahora cada cita trae un `appointment_ref` firmado (sin IDs internos) |
| `cancel_appointment` | Cambia el estado a `cancelled`. Códigos: `cancelled`, `already_cancelled` (idempotente), `confirmation_required`, `not_changeable`, `too_late`, `change_limit`, `ref_invalid`, `ref_expired`, `booking_failed` |
| `reschedule_appointment` | Edita fecha y hora (y profesional si se amplió la búsqueda). Códigos: `rescheduled`, `slot_taken`, `slot_invalid`, `slot_expired`, `duplicate_appointment`, `too_soon`, `too_far`, más los de cancelar |
| `find_available_slots` | Nuevos parámetros `reschedule_ref` (misma duración y procedimientos; la propia cita no ocupa su hueco) y `any_professional` (por defecto se busca con el mismo profesional) |

### Seguridad

- Exigen identidad `verified` y confirmación explícita (`user_confirmed`), como agendar.
- **`appointment_ref` firmado** (HMAC, vence con `AGENT_SLOT_TTL_MINUTES`, ligado a conversación y paciente). El modelo nunca maneja IDs de citas. Los tokens de horario (`slot_id`) y de cita (`appointment_ref`) llevan su tipo dentro de la firma: no son intercambiables. Un `slot_id` emitido para reprogramar solo sirve en `reschedule_appointment`, para esa cita, y no en `book_appointment`.
- Se revalida en código al ejecutar: la cita es del paciente, está `pending`/`confirmed`, empieza en el futuro y cumple la anticipación mínima.
- El motivo de cancelación **no se guarda** (no hay campo en `appointment`) ni se registra: el log solo indica si hubo motivo.

### Políticas (configurables)

| Regla | Variable | Defecto |
|---|---|---|
| Anticipación mínima para cancelar o reprogramar | `AGENT_CHANGE_MIN_NOTICE_MINUTES` | 60 (menos → `too_late` y deriva a personal) |
| Cambios por conversación y día | `AGENT_MAX_CHANGES_PER_DAY` | 3 (`conversation_agent_context.changes_today`) |

El horario nuevo sigue las reglas de la spec 30 (anticipación mínima, horizonte, una cita por día), excluyendo la propia cita.

### Efectos sobre otros módulos

- **Recordatorios (spec 28):** el recordatorio pendiente de una cita cancelada se marca `skipped` (el worker revalida al enviar). Una cita reprogramada conserva su recordatorio: si aún no salió, se arma con la fecha y hora vigentes; si ya se envió con el horario anterior, no se vuelve a enviar (un recordatorio por cita).
- **Personal:** no hay notificación. El cambio se ve en la agenda y el dashboard y en los logs `agent.appointment_cancelled` y `agent.appointment_rescheduled` (con `appointment_id` y `conversation_id`). Una cita `confirmed` reprogramada sigue `confirmed` sin revisión del personal.

### Pruebas

`tests/integration/test_agent_changes.py` (cancelar, reprogramar, seguridad de tokens, límites, recordatorios, herramientas y privacidad) y los casos de `appointment_ref` en `tests/unit/test_slot_token.py`.
