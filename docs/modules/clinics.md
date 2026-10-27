# Módulo `clinics`

## Propósito

Administrar las clínicas o sedes (spec 05). No asigna personal, horarios, citas ni pacientes.

## Persistencia

`clinic` (`id`, `name` VARCHAR(150) único, `description`, `address` VARCHAR(255), `phone`, `email`, `time_zone`, `is_active`, `created_at`, `updated_at`). `description`, `address`, `phone`, `email`, la auditoría y la unicidad de `name` se añadieron en la migración 0002 (ADR-005). `time_zone` (modelo original, por defecto `America/Lima`) **no se expone** en la API porque la spec no lo define.

## Endpoints

Prefijo `/api/v1/clinics`, envoltorio común de la Skill 02. Detalle de campos en OpenAPI.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/clinics` | 201 | 409, 422 |
| GET | `/clinics` | 200 | 422 |
| GET | `/clinics/{clinic_id}` | 200 | 404, 422 |
| PATCH | `/clinics/{clinic_id}` | 200 | 404, 409, 422 |
| PATCH | `/clinics/{clinic_id}/status` | 200 | 404, 422 |

- **Listado:** `page`, `page_size`, `name` (contiene), `is_active`, `sort_by` (`id`, `name`, `created_at`), `order`.
- **PATCH:** actualización parcial de `name`, `description`, `address`, `phone`, `email`. `name` y `address` no admiten `null`; `description`, `phone` y `email` sí (la borran).

## Reglas de negocio

- `name` y `address` obligatorios, con espacios externos eliminados. Unicidad de `name` sin distinguir mayúsculas (la restricción `UNIQUE` respalda ante concurrencia → 409).
- `phone` (tipo compartido en `shared/schemas/contact.py`): `+` inicial opcional, dígitos con separadores (espacio, guion, punto, paréntesis) y entre 6 y 15 dígitos; no se asume un formato nacional.
- `email`: formato válido (`EmailStr`; no se comprueba entrega).
- Desactivar solo cambia `is_active`; sin borrado físico.

## Errores y logs

`ClinicNotFoundError` (404), `ClinicNameAlreadyExistsError` (409). Eventos `clinic.created|updated|status_changed`.

## Pruebas

`tests/integration/test_clinics_api.py`.
