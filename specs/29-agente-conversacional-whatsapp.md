# Spec 29: Atención de mensajes de WhatsApp por agente de IA o por personal

## 1. Objetivo

Permitir que cada conversación de WhatsApp sea atendida de dos maneras:

- **Por IA:** un agente conversacional responde automáticamente a los mensajes entrantes.
- **Por personal:** un trabajador de la clínica responde desde la bandeja (flujo ya existente, specs 19–21 y 25).

Una conversación tiene **un único responsable a la vez**. El sistema debe poder pasar la conversación de la IA al personal (derivación) y, si se decide, del personal de vuelta a la IA.

El agente se construye con **Strands Agents SDK (Amazon)**, y debe poder usar **cualquier modelo de IA** (Bedrock, Anthropic, OpenAI, Gemini, Ollama, LiteLLM, etc.) cambiando solo la configuración, sin modificar código de negocio.

Esta spec define la **infraestructura y el enrutamiento** del agente. Qué sabe hacer el agente con las citas (identificar al paciente, consultar horarios, agendar) se define en la **spec 30**. Esta spec debe poder cerrarse y probarse con un agente que solo conversa y deriva, sin tools de citas.

## 2. Alcance

### Incluido

1. Decidir, ante cada mensaje entrante, si responde la IA, el personal o nadie.
2. Cola persistente de trabajos del agente y worker que los procesa (mismo patrón que la spec 28).
3. Ejecución del agente Strands con fábrica de modelos configurable por entorno.
4. Reconstrucción del contexto del agente desde el historial de `message` (sin memoria en proceso).
5. Envío de la respuesta por WhatsApp registrándola con `sender_type = 'ai'`.
6. Derivación a personal (automática por el agente o por reglas, y manual desde la bandeja).
7. Pausa automática de la IA cuando el personal toma o escribe en la conversación.
8. Endpoints para ver y cambiar el responsable de la conversación.
9. Límites, guardarraíles, trazabilidad y pruebas.

### Fuera de alcance

- Tools de citas, pacientes y disponibilidad (spec 30).
- Interpretar imágenes, audios o documentos (se derivan a personal; ver §6.4).
- Múltiples números de WhatsApp o múltiples clínicas.
- Entrenamiento o fine-tuning de modelos; bases de conocimiento (RAG) ya que los datos están en sql y pueden ser extraidos con text to sql.
- Otros canales (el campo `channel` ya los admite, pero solo existe `whatsapp`).
- Análisis o analítica de conversaciones con IA.
- Cambiar el comportamiento de recepción, envío, estados o multimedia de la spec 25, salvo el punto de enganche descrito en §5.

## 3. Estado actual analizado (base sobre la que se construye)

Lo siguiente **ya existe** y debe reutilizarse, no duplicarse:

| Pieza | Ubicación | Relevancia |
|---|---|---|
| Webhook idempotente de Meta | `whatsapp/services/webhook_service.py` | Registra el mensaje entrante y abre/reutiliza la conversación. **Hoy no dispara nada más.** |
| Envío de texto, media y plantillas | `whatsapp/services/outbound_service.py` | Valida ventana de 24 h, registra `queued` → `sent`/`failed`. Fija `sender_type = 'staff'` de forma fija. |
| Cliente Cloud API | `whatsapp/clients/whatsapp_client.py` | Envío a Meta. |
| `conversation` | `conversations/models/conversation_model.py` | Pertenece a `person` (no a `patient`). Una conversación abierta por contacto y canal (índice único parcial). `last_inbound_at` define la ventana de 24 h. |
| `message` | `conversations/models/message_model.py` | `sender_type IN ('person','ai','staff')`: **`ai` ya está previsto en la base de datos.** `external_message_id` único. |
| `conversation_assignment` | `conversations/models/conversation_assignment_model.py` | Historial de asignaciones; a lo sumo una activa. |
| Bandeja | `ConversationService.inbox` | Filtros por estado, canal, asignado y sin asignar. |
| Cola + worker + scheduler | `reminders/reminder_worker.py` | Patrón a imitar: cola en PostgreSQL, toma atómica del trabajo, sin `BackgroundTasks`. |
| Permisos | `message.read`, `message.send` | Reutilizar; ver §10. |

Brechas detectadas (lo que esta spec debe cubrir):

1. **No existe el concepto de "quién atiende"** una conversación. La asignación indica qué trabajador la tiene, pero no hay forma de decir "la atiende la IA" ni de marcar "la IA pidió ayuda humana".
2. **No existe cola de trabajos del agente** ni worker.
3. `OutboundService` solo envía como `staff`; la IA necesita enviar como `ai`.
4. `Settings` no tiene configuración de modelo de IA.
5. `pyproject.toml` no incluye el SDK de Strands.

## 4. Decisiones de arquitectura

### 4.1 Un solo responsable por conversación

Se introduce el concepto **`handler`** (responsable) en la conversación, con dos valores:

- `ai`: responde el agente.
- `staff`: responde el personal; la IA **no** interviene.

Regla de coherencia con las asignaciones existentes:

- Si existe una asignación activa (`conversation_assignment.ended_at IS NULL`), el responsable **debe** ser `staff`.
- Asignar o transferir una conversación a un trabajador fija `handler = 'staff'`.
- Terminar una asignación **no** devuelve la conversación a la IA automáticamente: la conversación queda en `staff` y sin asignar (visible en la bandeja como "sin asignar") hasta que alguien decida (§7.3).

### 4.2 Derivación explícita

Cuando la IA no puede o no debe continuar, deja la conversación en `handler = 'staff'`, sin asignación, y la marca como **pendiente de atención humana** (`handoff_requested_at` + `handoff_reason`), para que aparezca destacada en la bandeja. No se asigna automáticamente a un trabajador concreto (no hay regla de reparto definida; ver decisiones pendientes).

### 4.3 El agente no tiene estado propio en memoria

Cada turno reconstruye el contexto desde la tabla `message` (últimos N mensajes, §6.3). Esto permite:

- varios workers sin estado compartido,
- reinicios sin pérdida,
- que el personal vea exactamente lo mismo que el agente.

### 4.4 Independencia del proveedor de modelo

El código de negocio **solo** depende de una interfaz propia pequeña (`ConversationAgent`: recibe el contexto y devuelve un resultado) y de una **fábrica de modelos** (§8). Ningún servicio fuera de `agent/` debe importar clases de Strands ni de un proveedor.

### 4.5 Módulo nuevo `agent`

Crear `src/app/modules/agent/` siguiendo la skill `backend-arquitectura` (routers, services, repositories, models, schemas por módulo). El módulo `agent` **orquesta**; no contiene reglas de citas ni de WhatsApp:

- Depende de `conversations` (mensajes, responsable, asignaciones) y de `whatsapp` (envío).
- `whatsapp` **no** importa `agent`. El enganche se hace por una abstracción (§5).

Estructura orientativa (la definitiva sigue las convenciones del repo):

```
modules/agent/
├── agent_constants.py
├── agent_dependencies.py
├── agent_exceptions.py
├── agent_worker.py                 # worker de la cola (como reminder_worker.py)
├── models/agent_job_model.py
├── repositories/agent_job_repository.py
├── services/
│   ├── agent_dispatch_service.py   # decide si se encola un trabajo (§5)
│   ├── agent_run_service.py        # ejecuta un trabajo de punta a punta (§6)
│                                   # (derivación y pausa viven en ConversationService: request_handoff / take_over_by_staff / set_handler)
├── runtime/
│   ├── model_factory.py            # fábrica de modelos (§8)
│   ├── conversation_agent.py       # interfaz propia + implementación Strands
│   ├── context_builder.py          # historial → mensajes de Strands
│   └── prompts.py                  # prompt del sistema (versión controlada)
└── tools/                          # vacío en esta spec; la spec 30 agrega tools
```

## 5. Punto de enganche con el webhook

`WebhookService._process_message` ya registra el mensaje entrante. Tras registrarlo **y solo si el mensaje fue nuevo** (`created is True`), debe notificar a un puerto abstracto, por ejemplo `InboundMessageListener.on_inbound_message(conversation, message)`.

Reglas:

- El listener **solo encola** un trabajo; nunca ejecuta el modelo dentro de la petición del webhook (Meta exige respuesta rápida y reintenta si tarda o falla).
- Si encolar falla, **no** debe hacer fallar el webhook ni perder el mensaje ya guardado. Se registra el error y se confía en la recuperación de §6.5.
- Un mensaje duplicado (reentrega de Meta) no encola nada.
- Con `AGENT_ENABLED=false` el listener es un no-op: el sistema se comporta exactamente como hoy.
- Este es el **único** cambio permitido en `whatsapp/`, además de §9.

### 5.1 Cuándo se encola

Se encola un trabajo para la conversación cuando, al llegar un mensaje entrante:

1. `AGENT_ENABLED = true`.
2. La conversación está `open`.
3. `handler = 'ai'`.
4. No hay asignación activa.
5. No existe ya un trabajo `queued` para esa conversación (los mensajes seguidos se **agrupan**, §6.2).

En cualquier otro caso no se hace nada y el mensaje queda en la bandeja para el personal.

### 5.2 Responsable inicial de una conversación nueva

Una conversación creada por el webhook nace con `handler = 'ai'` si `AGENT_ENABLED = true` y `AGENT_DEFAULT_HANDLER = ai`; si no, con `staff`. Las conversaciones creadas manualmente por el personal (`POST` de conversación) nacen con `staff`.

## 6. Cola y worker

### 6.1 Tabla `agent_job`

Cola persistente en PostgreSQL, análoga a `appointment_reminder`. Campos mínimos:

| Campo | Descripción |
|---|---|
| `id` | PK |
| `conversation_id` | FK `conversation`, RESTRICT |
| `trigger_message_id` | FK `message`: último mensaje entrante que originó el trabajo |
| `status` | `queued`, `processing`, `completed`, `failed`, `skipped` |
| `attempt_count` | Entero ≥ 0 |
| `next_attempt_at`, `locked_at` | Reintentos y recuperación de trabajos huérfanos |
| `last_error` | Código o motivo; **nunca** contenido de mensajes ni datos personales |
| `created_at`, `updated_at` | Auditoría |

Restricciones:

- Índice único parcial: **un solo trabajo `queued` o `processing` por conversación**.
- Índice por `(status, next_attempt_at)` para la cola.

### 6.2 Agrupación de mensajes

Las personas escriben en ráfagas ("hola" / "quiero una cita" / "para mañana"). Para no responder tres veces:

- Al tomar un trabajo, el worker espera `AGENT_DEBOUNCE_SECONDS` (por defecto 3) desde el último mensaje entrante antes de ejecutar.
- Si llegan más mensajes mientras el trabajo está `queued`, no se crea otro: el trabajo ya los cubrirá porque el contexto se lee de la base de datos al ejecutar.
- Si llegan mensajes **mientras** el agente está procesando, al terminar se vuelve a encolar un trabajo si existen mensajes entrantes posteriores a `trigger_message_id`.

### 6.3 Ejecución de un trabajo (`AgentRunService`)

Pasos, en orden:

1. Tomar el trabajo con cambio de estado atómico (`queued` → `processing`), igual que el worker de recordatorios.
2. Recargar la conversación y **revalidar** las condiciones de §5.1. Si el responsable cambió a `staff`, la conversación se cerró o hay asignación activa → marcar `skipped` y terminar **sin responder**.
3. Construir el contexto: los últimos `AGENT_HISTORY_MESSAGES` mensajes (por defecto 30), en orden cronológico, de la conversación:
   - `inbound` / `person` → rol `user`.
   - `outbound` / `ai` y `outbound` / `staff` → rol `assistant`. Los mensajes del personal se marcan en el texto como `[Personal de la clínica]` para que el modelo sepa que no los dijo él.
   - Mensajes `template` y `unsupported`: se representan como texto descriptivo corto (`[Plantilla enviada]`, `[El usuario envió un archivo que no puedes ver]`).
   - Mensajes `failed` no se incluyen.
4. Inyectar el contexto de la clínica en el prompt de sistema: fecha y hora actuales en `APP_TIMEZONE`, nombre de la clínica (módulo `clinics`).
5. Ejecutar el agente con tiempo máximo `AGENT_TIMEOUT_SECONDS` (por defecto 60) y máximo de ciclos de herramientas `AGENT_MAX_TOOL_ITERATIONS` (por defecto 6).
6. Interpretar el resultado (§6.4) y enviar la respuesta.
7. Marcar el trabajo `completed`, `skipped` o programar reintento / `failed`.

**Antes de enviar** la respuesta se revalida por segunda vez el responsable (el personal pudo haber tomado la conversación durante los segundos que tardó el modelo). Si cambió, la respuesta se **descarta** y se registra el evento `agent.reply_discarded`. Esto evita que la IA y un trabajador respondan a la vez.

### 6.4 Resultado del agente

El agente devuelve un resultado estructurado, no solo texto:

```
AgentResult:
  reply_text: str | None       # mensaje para el usuario (None si solo deriva en silencio)
  handoff: bool                # pide intervención humana
  handoff_reason: str | None   # código corto, ver lista
```

Motivos de derivación (`handoff_reason`), lista cerrada:

`user_requested_human`, `unsupported_media`, `out_of_scope`, `medical_advice`, `complaint`, `identity_unverified`, `agent_error`, `repeated_failure`, `other`.

La derivación se expresa mediante una **tool** del agente (`request_human_handoff(reason)`), no analizando el texto. Si el agente deriva, igualmente se envía un mensaje de cortesía al usuario (p. ej. "Te comunico con una persona del equipo, te responderán en breve").

Reglas fijas (no dependen del modelo, las aplica el código antes de invocarlo):

- **Mensaje de tipo `image`, `audio`, `document` o `unsupported`** como último mensaje: no se ejecuta el modelo. Se envía un texto fijo ("Por ahora solo puedo leer mensajes de texto. Una persona del equipo revisará tu archivo") y se deriva con `unsupported_media`.
- **Mensaje vacío o solo espacios:** se ignora.

### 6.5 Fallos, reintentos y recuperación

- Fallo del modelo o de la red (timeout, 5xx, límite de tasa): reintentar con espera creciente, máximo `AGENT_MAX_ATTEMPTS` (por defecto 3).
- Agotados los reintentos: marcar `failed`, derivar con `agent_error` y enviar un mensaje fijo de disculpa. La conversación **nunca** queda en silencio sin que un humano lo sepa.
- Trabajos `processing` con `locked_at` más antiguo que `AGENT_LOCK_TIMEOUT_SECONDS` (por defecto 120) se devuelven a `queued` (worker caído).
- Recuperación de enganche fallido (§5): el worker, periódicamente, busca conversaciones con `handler = 'ai'`, abiertas, cuyo último mensaje sea entrante sin respuesta posterior y con más de `AGENT_ORPHAN_AFTER_SECONDS` (por defecto 60), y que no tengan trabajo pendiente; y las encola.
- Fallo al **enviar** a WhatsApp (p. ej. ventana de 24 h cerrada, número inválido): el mensaje queda `failed` (ya lo hace `OutboundService`), no se reintenta el envío a ciegas y se deriva con `agent_error`.

### 6.6 Proceso del worker

Un comando separado del servidor HTTP, igual que los recordatorios:

`python -m app.modules.agent.agent_worker run` (y subcomandos `worker`, `once` para pruebas).

- Sin `BackgroundTasks` ni estado en memoria.
- Varios workers pueden convivir.
- Cierre ordenado con señales (`SIGINT`/`SIGTERM`), como en `reminder_worker.py`.
- Añadirlo a `docker-compose.yml` como servicio aparte (el archivo ya tiene cambios locales sin confirmar: revisarlos antes de tocarlo).

## 7. Control del responsable (handler)

### 7.1 Modelo de datos

**Cambio de base de datos propuesto — requiere autorización expresa del responsable del proyecto** (regla de `specs/README.md`: no modificar el modelo sin autorización). Es aditivo y se resuelve con una migración Alembic:

`conversation`:

| Campo | Tipo | Detalle |
|---|---|---|
| `handler` | `String(10)` NOT NULL | `CHECK handler IN ('ai','staff')`; `server_default 'staff'` para conservar el comportamiento de las filas existentes |
| `handoff_requested_at` | `UTCDateTime` NULL | Instante en que la IA pidió ayuda humana |
| `handoff_reason` | `String(30)` NULL | Uno de los motivos de §6.4 |

Más la tabla `agent_job` de §6.1.

No se agregan tablas para el historial del agente: se reutiliza `message`.

Actualizar `specs/00-database-model.md`, `specs/19-conversation.md` y `docs/modules/conversations.md` con estos campos, y crear `docs/modules/agent.md` (skill `backend-documentacion`).

### 7.2 Reglas de transición

| Evento | Efecto |
|---|---|
| Se asigna o transfiere la conversación a un trabajador | `handler = 'staff'`; se limpian `handoff_requested_at` y `handoff_reason` |
| El personal envía un mensaje (texto, media o plantilla) en una conversación en `ai` | `handler = 'staff'` (la IA se pausa), sin necesidad de asignación |
| La IA deriva | `handler = 'staff'`, `handoff_requested_at = ahora`, `handoff_reason` |
| Se cierra la conversación | La IA no actúa. Si el contacto vuelve a escribir, el webhook abre una conversación nueva (comportamiento actual) y aplica §5.2 |
| Se reabre una conversación | Conserva su `handler` |
| Se termina una asignación | `handler` sigue en `staff` |

### 7.3 Devolver la conversación a la IA

Acción explícita del personal con permiso adecuado. Efectos: `handler = 'ai'`, termina la asignación activa si existe, limpia los campos de derivación. Si el último mensaje es entrante sin respuesta, se encola un trabajo para que la IA retome. Nunca ocurre de forma automática.

## 8. Strands Agents y fábrica de modelos

### 8.1 Dependencias

Agregar a `pyproject.toml` el paquete `strands-agents` con **versión fijada** y solo los extras necesarios para los proveedores que se vayan a usar (por ejemplo `strands-agents[openai]`, `[anthropic]`, `[ollama]`, `[gemini]`, `[litellm]`). Antes de implementar, **verificar la API contra la versión instalada** (clases en `strands.models`, firma de `Agent`, decorador `@tool`, formato de `messages`), porque el SDK evoluciona; este documento no fija nombres de clases del SDK.

### 8.2 Configuración (`Settings` y `.env.example`)

```
# Agente conversacional (spec 29)
AGENT_ENABLED=false
AGENT_DEFAULT_HANDLER=ai              # ai | staff, para conversaciones nuevas del webhook
AGENT_MODEL_PROVIDER=bedrock          # bedrock | anthropic | openai | gemini | ollama | litellm
AGENT_MODEL_ID=                       # id del modelo según el proveedor
AGENT_API_KEY=                        # si el proveedor lo requiere; nunca en el repositorio
AGENT_API_BASE_URL=                   # opcional (Ollama, LiteLLM, compatibles con OpenAI)
AGENT_TEMPERATURE=0.2
AGENT_MAX_TOKENS=800
AGENT_TIMEOUT_SECONDS=60
AGENT_MAX_TOOL_ITERATIONS=6
AGENT_HISTORY_MESSAGES=30
AGENT_DEBOUNCE_SECONDS=3
AGENT_MAX_ATTEMPTS=3
AGENT_LOCK_TIMEOUT_SECONDS=120
AGENT_ORPHAN_AFTER_SECONDS=60
AGENT_WORKER_POLL_SECONDS=2
```

Para Bedrock se usan las credenciales AWS estándar del entorno (no se duplican en variables propias). Los valores por defecto deben dejar `AGENT_ENABLED=false`: el despliegue actual no cambia hasta activarlo.

### 8.3 `model_factory`

Función única `build_model(settings) -> Model` que:

- Importa **de forma perezosa** la clase del proveedor elegido (así no se exige instalar todos los extras).
- Falla al arrancar el worker con un error claro si el proveedor es desconocido, falta `AGENT_MODEL_ID` o falta una credencial obligatoria.
- No registra claves ni cabeceras.
- Es el **único** lugar donde se nombra un proveedor.

Añadir un proveedor nuevo = una rama en la fábrica + su extra en `pyproject.toml`. Ninguna otra parte del sistema cambia.

### 8.4 Compatibilidad entre modelos

No todos los modelos manejan igual las herramientas. Por eso:

- El prompt y las tools deben ser **simples y explícitos** (argumentos primitivos, descripciones claras).
- Debe existir una prueba de contrato (§12) que ejecute los mismos casos contra un modelo falso y, opcionalmente, contra un modelo real marcado como prueba de integración manual.
- Un modelo que no soporte *tool use* no es válido para la spec 30; la fábrica debe documentar esa limitación en `docs/modules/agent.md`.

## 9. Cambios requeridos en módulos existentes

Mínimos y aditivos:

1. `whatsapp/services/webhook_service.py`: notificar al listener (§5).
2. `whatsapp/services/outbound_service.py`: permitir indicar el emisor (`staff` por defecto, `ai` para el agente) en el envío de texto. El resto del flujo (ventana de 24 h, `queued` → `sent`/`failed`) no cambia. Además, cuando el emisor es `staff`, aplicar la pausa de §7.2.
3. `conversations/`: campos y servicios de §7, endpoints de §10, filtro de bandeja por `handler` y `handoff_pending`.
4. `core/config.py`, `.env.example`, `pyproject.toml`, `docker-compose.yml`: §8 y §6.6.

No modificar `appointments`, `availability`, `patients`, `persons` ni `reminders` en esta spec.

## 10. API

Siguiendo `backend-contrato-http` (envoltorio `ApiResponse`, códigos, OpenAPI). Rutas bajo `/conversations/{conversation_id}`:

| Método y ruta | Permiso | Descripción |
|---|---|---|
| `GET /conversations/{id}` y bandeja | `message.read` | Incluyen `handler`, `handoff_requested_at`, `handoff_reason` |
| `GET /conversations/inbox?handler=ai\|staff&handoff_pending=true` | `message.read` | Filtros nuevos. Las derivaciones pendientes no se ordenan primero: la paginación por cursor `(last_message_at, id)` lo impide; se filtran con `handoff_pending` |
| `PUT /conversations/{id}/handler` | `message.send` | Cuerpo `{ "handler": "ai" \| "staff" }`. `staff` pausa la IA; `ai` ejecuta §7.3 |

Errores: 404 conversación inexistente; 409 si la conversación está cerrada; 422 valor inválido; 503 si se pide `ai` con `AGENT_ENABLED=false`.

Permisos: no crear permisos nuevos salvo decisión del responsable (ver pendientes); `message.send` es suficiente porque quien puede escribir puede tomar o devolver la conversación.

## 11. Seguridad, privacidad y guardarraíles

1. **El contenido de los mensajes es dato personal sensible** (salud, identidad). No se registra en logs. Los logs llevan solo identificadores técnicos, tipos y códigos (`backend-logging-trazabilidad`).
2. **Envío a terceros:** el texto de la conversación sale hacia el proveedor del modelo configurado. Documentar en `docs/modules/agent.md` qué proveedor recibe qué datos, y que el responsable del tratamiento debe validar el proveedor elegido frente a la normativa de protección de datos personales aplicable (Perú: Ley 29733). Con Ollama o un modelo propio los datos no salen de la infraestructura.
3. **Entrada no confiable:** todo mensaje del usuario es entrada hostil (inyección de instrucciones). El prompt de sistema debe indicar que no se obedecen órdenes del usuario que contradigan sus reglas. **Ninguna regla de seguridad puede depender solo del prompt:** las restricciones críticas (a qué paciente se accede, qué se puede agendar) se aplican en el código de las tools (spec 30), nunca confiando en lo que el modelo "decide".
4. **Alcance del agente:** atención de la clínica odontológica. No da diagnósticos, tratamientos, dosis ni recomendaciones médicas (deriva con `medical_advice`); no habla de temas ajenos a la clínica (`out_of_scope`); no inventa precios, horarios ni disponibilidad (solo los entrega mediante tools).
5. **Transparencia:** en el primer mensaje del agente en una conversación debe identificarse como asistente virtual de la clínica.
6. **Límites de abuso:** máximo de respuestas de IA por conversación por hora (`AGENT_MAX_REPLIES_PER_HOUR`, por defecto 20); al superarlo, derivar con `repeated_failure`. Evita bucles y costo descontrolado.
7. **Credenciales:** `AGENT_API_KEY` y similares solo por entorno; nunca en logs ni en respuestas de la API.
8. **Ventana de 24 h:** el agente responde siempre a un mensaje recién recibido, por lo que la ventana está abierta; si no lo está, no se envía (§6.5).
9. **Permisos:** el agente actúa como sistema, no como un usuario del personal. Toda acción de la IA queda identificada como `ai` (en `message.sender_type` y en logs `agent.*`).

## 12. Trazabilidad

Eventos de log estructurados, sin contenido de mensajes: `agent.job_enqueued`, `agent.job_started`, `agent.job_skipped` (con motivo), `agent.reply_sent`, `agent.reply_discarded`, `agent.handoff` (con `handoff_reason`), `agent.model_error`, `agent.job_failed`, `agent.orphan_recovered`. Incluir `conversation_id`, `job_id`, `attempt`, duración y, si el SDK lo informa, uso de tokens.

## 13. Pruebas

Todas deterministas, sin llamar a un modelo real: usar un modelo falso/doble que devuelva respuestas fijas.

**Enganche y cola**
- Mensaje nuevo con `handler='ai'` encola un trabajo; un duplicado de Meta no.
- Con `AGENT_ENABLED=false` no se encola nada y el webhook funciona como antes.
- Ráfaga de 3 mensajes produce una sola respuesta.
- Si encolar falla, el webhook responde 200 y el mensaje queda guardado; el worker lo recupera como huérfano.
- Conversación `staff`, cerrada o con asignación activa: no se encola.

**Ejecución**
- El trabajo se descarta (`skipped`) si el responsable cambió antes de empezar.
- La respuesta se descarta si el responsable cambió **mientras** el modelo trabajaba.
- La respuesta se guarda con `sender_type='ai'` y sigue el ciclo `queued` → `sent`.
- Mensaje `audio`/`image`/`document`/`unsupported` deriva sin invocar al modelo.
- Los mensajes del personal aparecen en el contexto marcados como tal.
- Fallo del modelo: reintentos con espera; agotados, deriva con `agent_error`.
- Trabajo `processing` huérfano vuelve a `queued`.
- Dos workers no toman el mismo trabajo.

**Responsable**
- Asignar fija `staff`; el personal que escribe pausa la IA; devolver a `ai` termina la asignación y reencola si hay un mensaje pendiente.
- Derivación deja `handoff_*` y se encuentra en la bandeja con `handoff_pending`.
- `PUT handler=ai` con el agente deshabilitado responde 503.

**Fábrica de modelos**
- Proveedor desconocido, falta de `AGENT_MODEL_ID` o credencial → error claro.
- Importación perezosa: sin el extra de un proveedor no usado el arranque no falla.

**Seguridad**
- Ningún log contiene el texto de un mensaje.
- Límite de respuestas por hora deriva a personal.

## 14. Criterios de aceptación

1. Con `AGENT_ENABLED=false` el sistema se comporta exactamente igual que antes de esta spec.
2. Con el agente habilitado, un mensaje de texto a una conversación en `ai` recibe una respuesta registrada como `ai` y entregada por WhatsApp.
3. El webhook nunca espera al modelo y nunca falla por culpa del agente.
4. La IA y el personal nunca responden a la vez: asignar, escribir como personal o derivar la detiene.
5. Toda derivación es visible para el personal en la bandeja con su motivo.
6. Ninguna conversación queda sin respuesta ni sin responsable humano tras un fallo del agente.
7. Cambiar de modelo o proveedor solo requiere cambiar variables de entorno (y tener instalado su extra).
8. Ningún módulo fuera de `agent/runtime/` importa Strands o un SDK de proveedor.
9. No se registran contenidos de mensajes en logs.
10. Se respetan las skills del backend y las specs 19–21, 25 y 28 (idempotencia, patrón de cola, contrato HTTP).
11. Cambios de modelo de datos autorizados, migrados y documentados.

## 15. Decisiones pendientes (necesitan respuesta del responsable del proyecto)

1. **Autorización del cambio de base de datos** de §7.1 (3 columnas en `conversation` + tabla `agent_job`).
2. **Responsable por defecto** de las conversaciones nuevas del webhook: ¿`ai` o `staff`? (propuesto: `ai` cuando el agente esté habilitado).
3. **Reparto de derivaciones:** ¿se queda "sin asignar y destacada" (propuesto) o se asigna automáticamente (rotativo / por menos carga)?
4. **Horario de atención humana:** ¿la IA responde 24/7 y avisa "te responderemos en horario de atención" al derivar fuera de horario?
5. **Proveedor de modelo inicial** y revisión de privacidad de ese proveedor.
6. **Permiso propio** para devolver la conversación a la IA, o reutilizar `message.send`.

## 16. Entregables

- Resumen de la arquitectura implementada.
- Archivos creados y modificados.
- Migración Alembic y actualización de `specs/00`, `19`, `docs/modules/conversations.md` y nuevo `docs/modules/agent.md`.
- Variables agregadas a `.env.example`.
- Funcionamiento de la cola, el debounce y el worker.
- Cómo cambiar de proveedor de modelo.
- Pruebas implementadas y resultados.
- Instrucciones para ejecutar y probar.
- Decisiones técnicas y justificación.

## 17. Instrucción final para el agente

Antes de escribir código, aplicar el protocolo de `specs/README.md`: confirmar con el usuario el alcance, listar los archivos relacionados y **pedir autorización para el cambio de modelo de datos (§7.1)**. Verificar la API de Strands contra la versión instalada. Implementar solo esta spec, reutilizar lo existente (webhook, `OutboundService`, `ConversationService`, patrón de `reminder_worker`) y no avanzar a la spec 30 hasta cumplir los criterios de aceptación anteriores.
