# Módulo `conversations`

## Propósito

Conversaciones por un canal (spec 19), sus mensajes (spec 20) y el historial de asignaciones al personal (spec 21). La conversación pertenece a `person` (no a `patient`).

## Persistencia

`conversation`, `message`, `conversation_assignment` (modelo original). Único cambio de esquema: índice único parcial `uq_conversation_assignment_active` sobre `conversation_assignment(conversation_id) WHERE ended_at IS NULL` (migración 0003, recomendado por la spec 21). Fechas-hora en UTC.

## Endpoints (prefijo `/api/v1`)

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST/GET | `/conversations` | 201 / 200 | 422 |
| GET | `/conversations/{conversation_id}` | 200 | 404 |
| PATCH | `/conversations/{conversation_id}/status` | 200 | 404, 422 |
| GET | `/persons/{person_id}/conversations` | 200 | 404 |
| GET/POST | `/conversations/{conversation_id}/messages` | 200 / 201 | 404, 422 |
| GET | `/conversations/{conversation_id}/messages/{message_id}` | 200 | 404 |
| PATCH | `/messages/{message_id}/delivery-status` | 200 | 404, 409, 422 |
| GET/POST | `/conversations/{conversation_id}/assignments` | 200 / 201 (200 si ya asignada) | 404, 409, 422 |
| PATCH | `/conversation-assignments/{assignment_id}/end` | 200 | 404, 409 |
| GET | `/staff-members/{staff_member_id}/conversations` | 200 | 404 |

## Conversaciones (spec 19)

- Canal ∈ `whatsapp` (lista de canales habilitados en `conversation_constants.py`); estado ∈ `open`, `closed`. `started_at` y las marcas de tiempo las fija el servidor.
- **Cerrar** fija `closed_at` y termina la asignación activa (misma transacción); **reabrir** limpia `closed_at` (decisión explícita, solo por `PATCH .../status`). Repetir el mismo estado no cambia nada. Los mensajes y el historial nunca se tocan.
- Una persona puede tener varias conversaciones por canal. `ConversationService.get_or_open` (para el futuro webhook) reutiliza la sesión abierta de la persona/canal y solo crea una si no existe.

## Mensajes (spec 20)

- `POST` crea mensajes **salientes internos**: `direction=outbound`, `message_type=text`, `delivery_status=queued`, `sent_at=NULL`; `sender_type` solo `ai` o `staff` (no se acepta `person`). Contenido de texto no vacío (máx. 4096). El contenido no se edita (no hay endpoint).
- **Entrantes:** `MessageService.record_inbound` los persiste (`inbound`, `person`, `received`) y es idempotente por (`conversation_id`, `external_message_id`); debe invocarse antes de IA o reglas. **No hay endpoint**: lo usará el webhook.
- **Entrega:** `queued → sent → delivered → read`; `failed` solo desde `queued`/`sent`. Eventos duplicados, atrasados o posteriores a un estado final se ignoran (no degradan). Los entrantes no cambian de estado (409). `sent_at` se fija una vez al primer estado de envío (con `occurred_at` si se informa).

## Asignaciones (spec 21)

- A lo sumo una activa por conversación (índice parcial). Asignar al mismo trabajador es idempotente (200). Transferir termina la anterior y crea la nueva **en una transacción**; si falla la nueva, se revierte también el cierre de la anterior (409).
- El personal debe existir (422) y poder recibir trabajo (409): persona activa, registro activo y `employment_status = active`. No se asignan conversaciones cerradas (409, regla añadida por coherencia con el cierre automático).
- `ended_at` nunca es anterior a `assigned_at`. Asignar no autoriza a leer la conversación (no hay autenticación todavía).

## Pendiente: webhook (specs 19 y 20)

`POST /webhooks/{provider}/messages` **no está implementado**: requiere el contrato y la validación de firma del proveedor, que no están definidos. Quedan sin implementar sus pruebas de reprocesamiento HTTP (la idempotencia está cubierta a nivel de servicio). Tampoco hay índice único parcial de `external_message_id` (su ámbito depende del proveedor); la idempotencia se resuelve en la aplicación.

## Pruebas

`test_conversations_api.py`, `test_messages_api.py`, `test_conversation_assignments_api.py`, `tests/unit/test_delivery_status.py`.
