# Integración con Cloudflare R2

Spec 25. Almacenamiento de los archivos multimedia de WhatsApp. Servicio reutilizable en `src/app/shared/storage/r2_storage.py` (sin lógica de WhatsApp). Referencia de Cloudflare añadida solo a este proyecto en `.agents/skills/cloudflare/` (skill oficial `cloudflare/skills`, referencias de R2).

## Diseño

- API compatible con S3 mediante `boto3` (firma `s3v4`, región `auto`, reintentos estándar de boto3 con tiempos de espera acotados).
- **Bucket privado:** no se activa acceso público ni dominio personalizado. El frontend nunca recibe credenciales ni URLs permanentes; los archivos se sirven a través de `GET /conversations/{id}/messages/{message_id}/media` tras comprobar el permiso `message.read`.
- PostgreSQL solo guarda la clave (`message_media.storage_key`).
- Clave: `whatsapp/conversations/{conversation_id}/messages/{message_id}/{uuid}{ext}`.

## Variables de entorno

| Variable | Valor |
|---|---|
| `R2_ACCOUNT_ID` | ID de la cuenta de Cloudflare |
| `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | Token de API de R2 (S3) con permiso de lectura y escritura **solo sobre este bucket** |
| `R2_BUCKET_NAME` | Nombre del bucket |
| `R2_REGION` | `auto` |
| `R2_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`; si se deja vacío se deriva de `R2_ACCOUNT_ID` |

Sin la configuración completa, solo fallan las operaciones con archivos (503): el envío de texto y plantillas no usa R2 (`LazyR2Storage` crea el cliente al primer uso).

## Configuración manual en Cloudflare (a cargo del desarrollador)

1. Dashboard → **R2 Object Storage** → crear un bucket (sin habilitar el acceso público `r2.dev` ni dominios personalizados).
2. R2 → **Manage R2 API Tokens** → crear un token con permiso *Object Read & Write* limitado a ese bucket; copiar el *Access Key ID* y el *Secret Access Key* (se muestran una vez) y el *Account ID*.
3. Completar las variables en `.env`.
4. Opcional: una regla de ciclo de vida del bucket para borrar objetos antiguos si la política de retención de la clínica lo exige (hoy el sistema no elimina archivos; `R2Storage.delete` existe para cuando se defina esa política).

## API del servicio

`R2Storage.upload(key, content, content_type)`, `download(key)`, `exists(key)`, `delete(key)`, `presigned_url(key, expires_in=300)`. Errores: `StorageObjectNotFoundError` (404), `StorageError` (502; se registra solo la operación, la clave y el código del proveedor), `StorageNotConfiguredError` (503). Eliminar un objeto inexistente no es un error.

## Pruebas

`tests/unit/test_r2_storage.py` usa el `Stubber` de botocore (sin red). Las pruebas de integración usan un `FakeStorage` en memoria. Pendiente de verificar contra un bucket real de R2.
