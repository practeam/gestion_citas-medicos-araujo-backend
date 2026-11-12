# Módulo `persons`

## Propósito

Registro y administración de los datos personales comunes (spec 06). Es la base de `patients` y `staff_members`. Registrar una persona **no** crea paciente ni personal.

## Persistencia

`person` (ver el modelo en `modules/persons/models/person_model.py`). Cambios de la migración 0002 (ADR-005): `document_type` y `document_number` pasan a ser opcionales (con `CHECK`: ambos o ninguno) y se añade `address`. `password_hash` existe en la tabla pero **nunca** se expone ni se modifica desde este módulo.

## Endpoints

Prefijo `/api/v1/persons`, envoltorio común de la Skill 02.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/persons` | 201 | 409, 422 |
| GET | `/persons` | 200 | 422 |
| GET | `/persons/{person_id}` | 200 | 404, 422 |
| PATCH | `/persons/{person_id}` | 200 | 404, 409, 422 |
| PATCH | `/persons/{person_id}/status` | 200 | 404, 422 |

- **Listado:** `name` (cada palabra debe aparecer en nombre, apellido paterno o materno), `document_type`, `document_number` (**coincidencia exacta** tras normalizar, por privacidad), `is_active`, `sort_by` (`id`, `last_name`, `first_name`, `created_at`), `order`, paginación.
- **PATCH:** parcial; `first_name` y `last_name` no admiten `null`; el resto sí (lo borra).

## Reglas de negocio

- **Documento:** `document_type` y `document_number` se indican juntos o se omiten juntos; no se asume ningún formato nacional. Normalización: tipo en mayúsculas (letras, dígitos, `_`); número sin espacios, en mayúsculas (letras, dígitos, `.`, `/`, `-`). Unicidad por (tipo, número) normalizados → 409. Varias personas sin documento no entran en conflicto. En un PATCH que deje el documento incompleto → 422.
- `birth_date` no puede ser futura (hoy se admite). `phone`, `phone_whatsapp` y `email` según `shared/schemas/contact.py`; no son identificadores únicos.
- **Dos números:** `phone` es el teléfono de contacto/llamadas y `phone_whatsapp` el número que usa el módulo de WhatsApp (migración `0007`). Ambos son opcionales e independientes; pueden ser iguales. Los mensajes entrantes se asocian a la persona por `phone_whatsapp` y, si ninguna lo tiene, por `phone`; los salientes y la bandeja usan `phone_whatsapp` y, si falta, `phone`. Un contacto nuevo creado por un webhook guarda su número solo en `phone_whatsapp`.
- Desactivar solo cambia `is_active`; no borra ni desactiva registros relacionados. Sin borrado físico.
- No se crean personas automáticamente.

## Servicio público

`PersonService` lo usan `patients` y `staff_members` para validar que la persona exista y esté activa.

## Errores y logs

`PersonNotFoundError` (404), `PersonDocumentAlreadyExistsError` (409), `PersonDocumentIncompleteError` (422). Eventos `person.created|updated|status_changed`, solo con `person_id` (sin datos personales).

## Pruebas

`tests/integration/test_persons_api.py`.
