# Módulo `agent`

Agente conversacional de WhatsApp (spec 29). Decide quién responde cada conversación —la **IA** o el **personal**— y, cuando responde la IA, ejecuta un agente construido con **Strands Agents SDK** sobre el modelo que se configure. Decisión y justificación: ADR-014 en [architecture-decisions.md](../architecture/architecture-decisions.md).

En esta fase el agente solo **conversa y deriva**. Las capacidades de citas (identificar pacientes, consultar horarios, agendar) las agrega la spec 30 como herramientas del agente.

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
└── tools/                                # herramientas del agente (la spec 30 las agrega)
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
2. **Cola.** `agent_job` (un solo trabajo activo por conversación, garantizado por un índice único parcial). Una ráfaga de mensajes amplía el trabajo pendiente y reinicia la espera `AGENT_DEBOUNCE_SECONDS`: se responde una sola vez. Los mensajes que llegan mientras el agente trabaja producen un trabajo nuevo al terminar.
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
