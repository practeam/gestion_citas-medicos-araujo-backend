# Módulo `reminders`

Recordatorios automáticos de citas (spec 28). Una vez al día busca las citas de las próximas 12 horas, registra un recordatorio por cada una, y un worker independiente los envía. El único canal de la primera versión es WhatsApp, pero la lógica no depende de él. Decisión y justificación: ADR-013 en [architecture-decisions.md](../architecture/architecture-decisions.md).

**No** expone endpoints HTTP, ni permisos, ni bandeja: no es un sistema de mensajería general. Tampoco envía mensajes manuales ni recibe mensajes.

## Estructura

```
modules/reminders/
├── reminder_constants.py                   # estados, ventana, reintentos
├── reminder_dependencies.py                # compone el servicio con el proveedor de WhatsApp
├── reminder_worker.py                      # programador diario y worker (proceso aparte)
├── models/reminder_model.py                # tabla appointment_reminder (registro + cola)
├── repositories/reminder_repository.py     # candidatos, cola y contexto del envío
├── providers/notification_provider.py      # contrato NotificationProvider y NotificationError
├── providers/whatsapp_notification_provider.py
└── services/reminder_service.py            # elegibilidad, cola, reintentos, estados
scripts/run_reminders.py                    # punto de entrada
```

## Flujo

```
07:00 (APP_TIMEZONE)  scheduler → ReminderService.enqueue_due   → appointment_reminder (queued)
                      worker    → ReminderService.process_queue → NotificationProvider → WhatsApp
Meta (webhook)       → apply_delivery_status                    → delivered / failed
```

### 1. Programador (encola, no envía)
Cada día a las 07:00 en la zona `APP_TIMEZONE` (por defecto `America/Lima`) calcula la ventana **`[ahora, ahora + 12 h)`**: se incluyen citas desde el instante de la ejecución y se excluye la del límite final exacto, las pasadas y las posteriores. No significa «12 horas antes de cada cita». Si no hay citas elegibles termina sin crear nada.

Una cita es elegible si: está `confirmed` (`pending`, `cancelled` y `completed` no generan recordatorio); su paciente y su persona están activos; `patient.allows_reminders` es verdadero (consentimiento); `person.phone_whatsapp` es un número válido (6 a 15 dígitos); y no tiene ya un recordatorio del tipo `whatsapp_12h`. El destino es **solo** `phone_whatsapp`, no `phone`. La búsqueda es una sola consulta con `JOIN` y `NOT EXISTS` (sin N+1), apoyada en `ix_appointment_starts_at_status`.

### 2. Cola persistente
La cola es la tabla `appointment_reminder`: sobrevive a reinicios del backend y de los procesos. Idempotencia: `UNIQUE (appointment_id, reminder_type)` en la base; si dos ejecuciones coinciden, la segunda choca con la restricción y se cuenta como duplicado, no como error.

| Estado | Significado |
|---|---|
| `queued` | Pendiente de enviar (o de reintentar cuando llegue `next_attempt_at`) |
| `processing` | Tomado por un worker |
| `sent` | Meta **aceptó** la solicitud de envío (no implica entrega) |
| `delivered` | Confirmación de entrega o lectura recibida por webhook |
| `failed` | Rechazo definitivo o reintentos agotados |
| `uncertain` | No se sabe si el mensaje salió; **no se reintenta** |
| `skipped` | El worker comprobó que ya no procedía enviarlo |

`last_error` guarda solo un código (`connection_error`, `rate_limited`, `meta_error_<código>`, `outcome_unknown`, `worker_interrupted`…) o el motivo de la omisión; nunca datos personales.

### 3. Worker
Toma los trabajos vencidos con un `UPDATE … WHERE status = 'queued'` atómico, así que un trabajo no se procesa dos veces aunque haya varios workers. Cada trabajo tiene su propia transacción: el error de uno no detiene a los demás. Antes de enviar vuelve a validar todo con los datos actuales: que la cita exista y siga `confirmed`, que el paciente esté activo y con consentimiento, que el teléfono sea válido, que la cita no haya pasado ni quede fuera de la ventana de su ejecución (p. ej. reprogramada) y que no tenga ya un envío. Si algo falla, `skipped` con el motivo.

- **Reintentos:** solo ante errores donde la solicitud no llegó a Meta (`connection_error`) o hubo límite de tasa (`rate_limited`). Hasta 3 intentos con espera de 60 s y 120 s. Un rechazo de Meta (plantilla inexistente, número inválido…) falla sin reintentar.
- **Resultado desconocido:** tiempo de espera, `5xx` o respuesta ilegible → `uncertain`. No se reintenta a ciegas porque podría duplicar el mensaje.
- **Worker caído:** un trabajo `processing` sin avance durante 10 minutos pasa a `uncertain`.
- **Proveedor sin configurar:** la cola no se toca.

### 4. Contenido
Se arma al enviar con los datos vigentes: nombre del paciente, fecha (`dd/mm/aaaa`) y hora (`HH:MM`) en `APP_TIMEZONE`, y el motivo: los procedimientos de la cita (sin repetidos), si no hay, `appointment.reason`, y si tampoco, «Atención odontológica». Se limpia a una línea y se limita a 120 caracteres.

## Proveedores de notificación
`NotificationProvider` (`providers/notification_provider.py`) define cómo se entrega; la lógica define qué y a quién. Un canal nuevo implementa `channel`, `is_configured` y `send_reminder`, y se elige en `reminder_dependencies.py`, sin tocar la elegibilidad ni el proceso.

### `WhatsAppNotificationProvider`
Reutiliza `WhatsAppClient` y las variables `WHATSAPP_*` del módulo [whatsapp](whatsapp.md); no crea otro cliente ni duplica credenciales.

| Modo | Plantilla | Parámetros |
|---|---|---|
| Prueba (`WHATSAPP_REMINDER_TEST_MODE=true`, **valor por defecto**) | `hello_world` (`en_US`) | Ninguno: no admite parámetros personalizados |
| Definitivo | `appointment_reminder` (`es`) | 4 en el cuerpo: paciente, fecha, hora, motivo |

No se asume que `appointment_reminder` exista: está desactivada hasta poner `WHATSAPP_REMINDER_TEST_MODE=false`. Si se activa sin estar aprobada por Meta, el envío es rechazado y el recordatorio queda `failed` sin reintentos, con el código de Meta en `last_error`. Como estos mensajes los inicia la clínica, solo se pueden enviar plantillas aprobadas.

## Configuración (`.env.example`)

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `WHATSAPP_REMINDER_TEST_MODE` | `true` | Usa la plantilla de prueba |
| `WHATSAPP_REMINDER_TEST_TEMPLATE` | `hello_world` | Plantilla de prueba |
| `WHATSAPP_REMINDER_TEST_LANGUAGE` | `en_US` | Idioma de la plantilla de prueba (`hello_world` solo existe en inglés) |
| `WHATSAPP_REMINDER_TEMPLATE` | `appointment_reminder` | Plantilla definitiva |
| `WHATSAPP_REMINDER_LANGUAGE` | `es` | Idioma de la plantilla definitiva |
| `REMINDER_WORKER_POLL_SECONDS` | `5` | Espera del worker con la cola vacía |
| `APP_TIMEZONE` | `America/Lima` | Zona del programador y de las fechas del mensaje |

## Ejecución

Requiere la migración `0008` y la configuración de WhatsApp. Se ejecuta aparte de `uvicorn`:

```
alembic upgrade head
python scripts/run_reminders.py run         # programador (07:00) + worker en un proceso
python scripts/run_reminders.py scheduler   # solo el programador
python scripts/run_reminders.py worker      # solo el worker (puede haber varios)
python scripts/run_reminders.py enqueue     # busca y encola una vez (prueba manual)
```

**Prueba manual con `hello_world`:** deje `WHATSAPP_REMINDER_TEST_MODE=true`; cree un paciente con `phone_whatsapp` válido y una cita `confirmed` que empiece en las próximas 12 horas; ejecute `enqueue` y luego `worker`. En el teléfono llega la plantilla `hello_world` y la fila queda `sent`; cuando Meta confirme la entrega por el webhook, `delivered`. Con el número de prueba de Meta, el destinatario debe estar en su lista de destinatarios autorizados.

## Logs
Eventos con identificadores, sin teléfonos ni nombres: `reminder.enqueue_completed` (cuentas), `reminder.sent`, `reminder.skipped` (motivo), `reminder.retry_scheduled`, `reminder.failed`, `reminder.uncertain`, `reminder.recovered_stale`, `reminder.delivery_status`, `reminder.provider_not_configured`, `reminder.processing_error`, `reminder.scheduler_waiting`, `reminder.worker_started`.

## Límites conocidos
- La ventana de las 07:00 a las 19:00 no cubre las citas posteriores de ese mismo día.
- Si el proceso estaba caído a las 07:00, ese día no se recupera solo; `enqueue` lo hace y es idempotente.
- Una cita se recuerda **una vez**: si se reprograma después de recordarla, no se envía un segundo recordatorio.
- No hay endpoints para consultar los recordatorios; se consultan en la tabla `appointment_reminder`.
- Las pruebas verifican la concurrencia con sesiones independientes sobre SQLite; el comportamiento con varios procesos sobre PostgreSQL real se apoya en el `UPDATE` atómico y no se simula en las pruebas.

## Pruebas
`tests/integration/test_reminders.py`: ventana (límites inferior y superior, pasada, fuera), pacientes y estados de cita, consentimiento y teléfono, contenido, idempotencia y restricción única, envío, errores de Meta, reintentos, estado incierto, aislamiento de fallos, revalidación en el worker, persistencia tras reinicio, reclamo concurrente, proveedor de WhatsApp (ambos modos) y confirmación de entrega por webhook. Ninguna usa mensajes reales.

```
.venv\Scripts\python -m pytest tests/integration/test_reminders.py
```
