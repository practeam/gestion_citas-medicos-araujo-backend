# Módulo `conversations`

## Propósito

Conversaciones por un canal (spec 19), sus mensajes (spec 20) y el historial de asignaciones al personal (spec 21). La conversación pertenece a `person` (no a `patient`).

## Persistencia

`conversation`, `message`, `message_media` (spec 26) y `conversation_assignment`. Cambios de esquema sobre el modelo original: índice único parcial `uq_conversation_assignment_active` (migración 0003, spec 21) y, para la mensajería de WhatsApp (migración 0005, spec 25), en `conversation` las columnas `external_contact_id`, `last_message_at` y `last_inbound_at` con sus índices, en `message` el índice único parcial del `wamid` y el índice de historial por cursor, y la tabla `message_media`. Fechas-hora en UTC. Campos, justificación e índices: specs [19](../../specs/19-conversation.md), [20](../../specs/20-message.md), [26](../../specs/26-message-media.md).

## Responsable de la conversación (spec 29)

`conversation.handler` (`ai`/`staff`), `handoff_requested_at` y `handoff_reason` (migración `0009`). Asignar una conversación o enviar un mensaje como personal fija `staff` y limpia la derivación; `PUT /conversations/{id}/handler` lo cambia explícitamente. La bandeja acepta `handler` y `handoff_pending`. Detalle del flujo en [agent.md](agent.md).

## Endpoints (prefijo `/api/v1`)

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST/GET | `/conversations` | 201 / 200 | 422 |
| GET | `/conversations/inbox` | 200 | 422 |
| GET | `/conversations/{conversation_id}` | 200 | 404 |
| PATCH | `/conversations/{conversation_id}/status` | 200 | 404, 422 |
| GET | `/persons/{person_id}/conversations` | 200 | 404 |
| GET | `/conversations/{conversation_id}/messages` | 200 | 404, 422 |
| GET | `/conversations/{conversation_id}/history` | 200 | 404, 422 |
| GET | `/conversations/{conversation_id}/messages/{message_id}` | 200 | 404 |
| PATCH | `/messages/{message_id}/delivery-status` | 200 | 404, 409, 422 |
| POST/GET | envío y archivos de `/conversations/{id}/messages...` y `/webhooks/whatsapp` | — | ver [whatsapp.md](whatsapp.md) |
| GET/POST | `/conversations/{conversation_id}/assignments` | 200 / 201 (200 si ya asignada) | 404, 409, 422 |
| PATCH | `/conversation-assignments/{assignment_id}/end` | 200 | 404, 409 |
| GET | `/staff-members/{staff_member_id}/conversations` | 200 | 404 |

## Conversaciones (spec 19)

- Canal ∈ `whatsapp` (lista de canales habilitados en `conversation_constants.py`); estado ∈ `open`, `closed`. `started_at` y las marcas de tiempo las fija el servidor.
- **Cerrar** fija `closed_at` y termina la asignación activa (misma transacción); **reabrir** limpia `closed_at` (decisión explícita, solo por `PATCH .../status`). Repetir el mismo estado no cambia nada. Los mensajes y el historial nunca se tocan.
- Una persona puede tener varias conversaciones por canal, salvo que compartan contacto externo y ambas estén abiertas (409; índice único parcial). `get_or_open` reutiliza la sesión abierta de la persona; `get_or_open_for_contact` (webhook) reutiliza la del contacto externo o crea la conversación y, si hace falta, una `person` mínima.
- **Bandeja** (`/conversations/inbox`): orden por `last_message_at`, cursor `(last_message_at, id)`; sin cursor muestra las últimas 24 h y con `next_cursor` se retrocede. Filtros `status`, `channel`, `assignment` (`all`/`unassigned`/`mine`). Cada elemento trae contacto, asignación activa, último mensaje y estado de la ventana de 24 h.

## Mensajes (spec 20)

- El `POST` de mensajes ya **envía por WhatsApp** (módulo [`whatsapp`](whatsapp.md)): registra `queued`, envía y deja `sent` o `failed`; el remitente es siempre `staff` y se exige la ventana de 24 h (plantillas fuera de ella). Contenido de texto no vacío (máx. 4096). El contenido no se edita (no hay endpoint). `MessageService.create_outbound` deja el mensaje `queued` (`sent_at=NULL`) y lo usa el servicio de envío.
- **Historial** (`/conversations/{id}/history`): cursor `(created_at, id)`; sin cursor, últimas 24 h; cada página en orden cronológico. El listado por páginas (`/messages`) se conserva para auditoría y filtros.
- **Entrantes:** `MessageService.record_inbound` los persiste (`inbound`, `person`, `received`) y es idempotente por `external_message_id` (global, con índice único parcial); lo invoca el webhook antes de cualquier otra regla.
- **Entrega:** `queued → sent → delivered → read`; `failed` solo desde `queued`/`sent`. Eventos duplicados, atrasados o posteriores a un estado final se ignoran (no degradan). Los entrantes no cambian de estado (409). `sent_at` se fija una vez al primer estado de envío (con `occurred_at` si se informa). Los estados de Meta se aplican por `wamid` (`apply_provider_status`); `played` cuenta como `read`.

## Asignaciones (spec 21)

- A lo sumo una activa por conversación (índice parcial). Asignar al mismo trabajador es idempotente (200). Transferir termina la anterior y crea la nueva **en una transacción**; si falla la nueva, se revierte también el cierre de la anterior (409).
- El personal debe existir (422) y poder recibir trabajo (409): persona activa, registro activo y `employment_status = active`. No se asignan conversaciones cerradas (409, regla añadida por coherencia con el cierre automático).
- `ended_at` nunca es anterior a `assigned_at`. Asignar no autoriza a leer la conversación (no hay autenticación todavía).

## Webhook y WhatsApp

Implementados en el módulo [`whatsapp`](whatsapp.md) (spec 25). Esta documentación conserva el modelo y las reglas de conversaciones y mensajes; el contrato del proveedor, la firma y la configuración están en [whatsapp-cloud-api.md](../integrations/whatsapp-cloud-api.md).

## Pruebas

`test_conversations_api.py`, `test_messages_api.py`, `test_conversation_assignments_api.py`, `test_conversation_inbox_api.py`, `test_whatsapp_schema.py`, `tests/unit/test_delivery_status.py`. Para crear mensajes en cola sin enviar, las pruebas usan `helpers.queue_message`.
