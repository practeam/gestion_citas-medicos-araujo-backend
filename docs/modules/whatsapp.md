# Módulo `whatsapp`

## Propósito

Adaptador entre el sistema y WhatsApp Business Cloud API (spec 25): webhook de Meta, envío de mensajes y gestión de los archivos multimedia (R2). **No tiene tablas ni reglas de negocio propias**: persiste mediante los servicios de [`conversations`](conversations.md) y [`persons`](persons.md). Detalle de la integración, variables y configuración en Meta: [whatsapp-cloud-api.md](../integrations/whatsapp-cloud-api.md); R2: [cloudflare-r2.md](../integrations/cloudflare-r2.md).

## Estructura

```
modules/whatsapp/
├── whatsapp_router.py        # webhook (GET/POST), envío (texto/media/plantilla) y descarga de adjuntos
├── whatsapp_dependencies.py  # cliente compartido, almacenamiento, servicios
├── whatsapp_constants.py     # reglas de multimedia (MIME, extensiones, tamaños, firmas)
├── whatsapp_exceptions.py
├── whatsapp_signature.py     # validación de X-Hub-Signature-256
├── clients/whatsapp_client.py        # Graph API (httpx): único lugar que habla con Meta
├── schemas/whatsapp_schemas.py       # carga del webhook (tolerante) y solicitud de plantilla
└── services/
    ├── webhook_service.py    # mensajes entrantes y estados
    ├── outbound_service.py   # validar → ventana 24 h → queued → enviar → sent/failed
    └── media_service.py      # descarga a R2 y entrega de archivos
```

## Endpoints (prefijo `/api/v1`)

| Método | Ruta | Permiso | Éxito | Errores |
|---|---|---|---|---|
| GET | `/webhooks/whatsapp` | público (verify token) | 200 texto plano | 403, 503 |
| POST | `/webhooks/whatsapp` | público (firma) | 200 | 403, 500, 503 |
| POST | `/conversations/{id}/messages` | `message.send` | 201 | 404, 409, 422, 502, 503 |
| POST | `/conversations/{id}/messages/media` | `message.send` | 201 | 404, 409, 422, 502, 503 |
| POST | `/conversations/{id}/messages/template` | `message.send` | 201 | 404, 422, 502, 503 |
| GET | `/conversations/{id}/messages/{message_id}/media` | `message.read` | 200 binario | 404, 409, 502, 503 |

Los dos endpoints del webhook son los únicos públicos además del login; se autentican con el verify token y la firma de Meta, no con JWT (`test_endpoint_protection.py` los lista de forma explícita).

## Dependencias y límites

- Depende de `conversations` (servicios `ConversationService`/`MessageService` y los modelos `Message`/`MessageMedia`, solo como tipos) y de `persons` (`PersonService`). `conversations` **no** depende de `whatsapp`.
- **Recordatorios:** el cliente de este módulo también lo usa `reminders` (a través de su proveedor de WhatsApp). Si un estado de entrega del webhook no corresponde a un mensaje de la bandeja, se ofrece a `ReminderService.apply_delivery_status`. `WhatsAppApiError.outcome_unknown` indica que el envío pudo haber salido (tiempo de espera, `5xx` o respuesta ilegible) y no debe reintentarse a ciegas.
- **Número del contacto:** el módulo usa `person.phone_whatsapp` (con `phone` como respaldo para datos anteriores) para asociar los mensajes entrantes a una persona y para elegir el destinatario de los salientes. Ver [persons.md](persons.md).
- Usa `shared/storage` (R2). El servicio de R2 se inyecta de forma perezosa (`LazyR2Storage`).
- No toca citas, horarios ni disponibilidad.

## Pruebas

`tests/unit/test_whatsapp_primitives.py`, `test_whatsapp_client.py`, `test_r2_storage.py`; `tests/integration/test_whatsapp_webhook_api.py`, `test_whatsapp_send_api.py`. Los dobles (`FakeWhatsAppClient`, `FakeStorage`) están en `tests/integration/fakes.py`; no se usan credenciales reales ni se envían mensajes.
