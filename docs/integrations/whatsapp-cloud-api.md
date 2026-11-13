# Integración con WhatsApp Business Cloud API

Spec 25. Módulo [`whatsapp`](../modules/whatsapp.md). Un único número de WhatsApp Business compartido por la clínica; no hay tabla de cuentas ni de eventos de webhook.

## Qué hace y qué no

- Recibe mensajes de texto, imagen, audio y documento y los estados `sent`, `delivered`, `read` y `failed`.
- Envía texto, imagen, audio, documento y plantillas aprobadas.
- No hay IA, respuestas automáticas ni agendamiento (fuera de alcance de esta fase). Los **recordatorios de citas** los envía el módulo [`reminders`](../modules/reminders.md) con plantillas, reutilizando este cliente y estas variables.
- El frontend nunca habla con Meta ni recibe sus credenciales.

## Variables de entorno

Definidas en `core/config.py` y listadas, vacías, en `.env.example`. Sin ellas la integración queda desactivada (webhook y envío responden 503); el resto de la API funciona.

| Variable | Origen en Meta |
|---|---|
| `WHATSAPP_ACCESS_TOKEN` | Token de acceso del usuario del sistema (permanente) con `whatsapp_business_messaging` y `whatsapp_business_management` |
| `WHATSAPP_PHONE_NUMBER_ID` | WhatsApp → API Setup → *Phone number ID* (los webhooks de otro número se ignoran) |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | WhatsApp → API Setup → *WhatsApp Business Account ID* (reservada; hoy no la usa ningún endpoint) |
| `WHATSAPP_APP_SECRET` | App → Settings → Basic → *App secret* (firma de los webhooks) |
| `WHATSAPP_VERIFY_TOKEN` | Cadena aleatoria que usted elige; debe coincidir con la que escribe en el panel de Meta |
| `WHATSAPP_API_VERSION` | Versión de Graph API (`v27.0` en los ejemplos de la documentación vigente de Meta). Confirme en el panel que sea una versión activa |

Genere el verify token con `python -c "import secrets; print(secrets.token_urlsafe(32))"`. No suba valores reales al repositorio.

## Configuración manual en Meta (a cargo del desarrollador)

1. Crear una app de tipo *Business* en [Meta for Developers](https://developers.facebook.com/) y agregar el producto **WhatsApp**.
2. Asociar o registrar el número de la clínica y anotar su *Phone number ID* y el *WhatsApp Business Account ID*.
3. Crear un **usuario del sistema** en el Business Manager, asignarle la app y la cuenta de WhatsApp y generar un token permanente. El token temporal del panel caduca en horas.
4. Copiar el *App secret*.
5. Exponer el backend con HTTPS público (en desarrollo, un túnel; Meta no acepta `http://`).
6. WhatsApp → Configuration → **Webhook**: *Callback URL* `https://<dominio>/api/v1/webhooks/whatsapp` y el verify token; Meta hace un `GET` de verificación (el backend devuelve el `hub.challenge`). Suscribir el campo **`messages`**.
7. Crear y enviar a aprobación las **plantillas** que necesite la clínica (nombre en minúsculas y `_`, idioma como `es` o `es_PE`). Fuera de la ventana de 24 h solo se pueden enviar plantillas aprobadas.
8. Verificar el negocio y subir de nivel de mensajería cuando corresponda (límites y calidad del número los gestiona Meta).

## Webhook

`GET /api/v1/webhooks/whatsapp` — verificación: responde `200` con el `hub.challenge` **en texto plano** si `hub.mode = subscribe` y el verify token coincide (comparación en tiempo constante); `403` si no. Excepción documentada al envoltorio JSON común: es lo que exige Meta.

`POST /api/v1/webhooks/whatsapp` — eventos:

- **Firma:** `X-Hub-Signature-256: sha256=<HMAC-SHA256 del cuerpo crudo con el App secret>`. Se valida **antes** de interpretar el JSON; sin firma válida, `403` y no se guarda nada. El verify token no autentica las notificaciones.
- **Respuesta:** `200` con el envoltorio común y un resumen. Si algún evento del lote falla, `500` para que Meta reintente (reintenta durante 7 días). Un cuerpo con firma válida pero forma inesperada se confirma con `200` y se ignora, para evitar reintentos inútiles.
- **Lotes:** una entrega puede traer varios eventos; cada mensaje y estado se procesa de forma independiente.
- **Idempotencia:** el `wamid` es único globalmente (índice único parcial); una reentrega no inserta de nuevo ni abre otra conversación.
- **Número:** se ignora todo evento cuyo `metadata.phone_number_id` no sea el configurado, y los campos distintos de `messages`.

### Contacto: `wa_id` y BSUID
La documentación vigente de Meta indica que `contacts[].wa_id` y `messages[].from` pueden **faltar** cuando el usuario usa un nombre de usuario y no expone su número; `user_id`/`from_user_id` (BSUID) siempre viene. El sistema guarda como `external_contact_id` el `wa_id` si existe y, si no, el BSUID, y para responder usa `to` (número) o `recipient` (BSUID) según corresponda. Las plantillas de autenticación no se pueden enviar a un BSUID (error `131062` de Meta).

### Tipos de mensaje
`text`, `image`, `audio`, `document`. Cualquier otro tipo (video, sticker, ubicación, reacción…) se guarda como `unsupported` con un marcador de texto, para que el personal vea que el contacto escribió; abre igualmente la ventana de 24 h.

### Estados
`sent`, `delivered`, `read` y `failed` se aplican con las reglas de la spec 20; `played` (nota de voz reproducida) se trata como `read`. Meta no envía `delivered` si el usuario lee el mensaje al llegar: `read` salta directamente. En `failed` se registra el código y el título del error (no el detalle, que puede incluir datos del contacto).

## Envío

| Endpoint | Cuerpo | Ventana de 24 h |
|---|---|---|
| `POST /conversations/{id}/messages` | `{"content": "..."}` | exigida |
| `POST /conversations/{id}/messages/media` | `multipart`: `file`, `caption` opcional | exigida |
| `POST /conversations/{id}/messages/template` | `{"template_name", "language_code", "components"?}` | no aplica |

Permiso `message.send`. El remitente siempre es `staff`. La ventana se calcula con `conversation.last_inbound_at` (último mensaje del contacto); si Meta responde `131047` (re-engagement) también se devuelve 409.

Errores: `409` ventana cerrada, `422` datos o archivo inválidos o contacto sin forma de enviarle, `502` rechazo o caída de Meta o de R2, `503` integración sin configurar. El mensaje queda registrado y, si falló, en `failed`.

**Reintentos controlados:** un envío no es idempotente, así que solo se reintenta (hasta 3 intentos) cuando la solicitud no llegó a Meta (error de conexión) o fue rechazada por límite de tasa (`429`). Nunca tras un tiempo de espera de lectura ni un `5xx`, porque podría duplicar el mensaje en el teléfono. Subir, consultar y descargar archivos sí se reintenta (ante `5xx` y tiempos de espera).

## Multimedia
Ver [specs/26-message-media.md](../../specs/26-message-media.md) y [cloudflare-r2.md](cloudflare-r2.md). Datos relevantes de Meta: la URL de descarga caduca a los 5 minutos y requiere `Authorization: Bearer`; los `media_id` de los webhooks caducan a los 7 días y los subidos por la API a los 30; los archivos entrantes de más de 100 MB provocan el error `131052`.

## Cómo ejecutar y probar

```
alembic upgrade head          # migración 0005
uvicorn app.main:app --reload --app-dir src
```

1. Con el túnel activo, configure el webhook (paso 6). Meta debe mostrar la verificación como correcta.
2. Escriba desde un teléfono al número de la clínica: en `GET /api/v1/conversations/inbox` aparece la conversación y en `GET /api/v1/conversations/{id}/history` el mensaje.
3. Responda con `POST /api/v1/conversations/{id}/messages`; los estados llegan por webhook.
4. Pruebas automatizadas (sin credenciales ni mensajes reales: usan dobles en memoria y un transporte HTTP simulado):

```
.venv\Scripts\python -m pytest tests/unit/test_whatsapp_primitives.py tests/unit/test_whatsapp_client.py tests/unit/test_r2_storage.py tests/integration/test_whatsapp_webhook_api.py tests/integration/test_whatsapp_send_api.py tests/integration/test_conversation_inbox_api.py tests/integration/test_whatsapp_schema.py
```

## Seguridad

- Firma validada con el App secret y comparación en tiempo constante; verify token comparado en tiempo constante.
- El token de acceso solo viaja en la cabecera `Authorization`; no se registra y los mensajes de error al consumidor no incluyen el texto de Meta (solo el código).
- Los logs no incluyen el contenido de los mensajes ni números de teléfono; registran ids, tipos, códigos y duración.
- Nunca se usan nombres de archivo externos como clave de almacenamiento; el bucket es privado.

## Limitaciones conocidas

- Un estado (`delivered`/`read`) que llegue antes de que se guarde el `wamid` de un mensaje recién enviado no se puede asociar y se descarta; el siguiente estado sí se aplica.
- Hoy el adjunto entrante se descarga dentro de la solicitud del webhook (volumen bajo, un solo número); un archivo muy grande alarga la respuesta a Meta, que reintenta de forma idempotente.
- Los endpoints de envío no se probaron contra la API real de Meta, solo contra dobles; la primera prueba end-to-end requiere las credenciales del apartado anterior.
