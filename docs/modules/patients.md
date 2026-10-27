# Módulo `patients`

## Propósito

Registro y administración de pacientes (spec 07). Cada paciente referencia una persona existente (`person_id`); los datos personales viven solo en `person`.

## Persistencia

`patient` (`id`, `person_id` único, `patient_number` único opcional, `notes`, `is_active`, `created_at`, `updated_at`, más `registered_at` y `allows_reminders` del modelo original, que no se exponen). `patient_number`, `is_active` y la auditoría se añadieron en la migración 0002 (ADR-005). `patient_special_condition` solo tiene modelo.

## Endpoints

Prefijo `/api/v1/patients`, envoltorio común de la Skill 02.

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/patients` | 201 | 409, 422 |
| GET | `/patients` | 200 | 422 |
| GET | `/patients/{patient_id}` | 200 | 404, 422 |
| PATCH | `/patients/{patient_id}` | 200 | 404, 409, 422 |
| PATCH | `/patients/{patient_id}/status` | 200 | 404, 422 |

- Las respuestas incluyen `person` (resumen: nombres, documento, estado) leído de `person`, sin duplicarlo.
- **Listado:** `name` (nombre/apellidos de la persona), `document_number` (exacto), `patient_number` (exacto), `is_active`, `sort_by` (`id`, `created_at`, `patient_number`, `last_name`), `order`, paginación.
- **PATCH:** solo `patient_number` y `notes` (parcial; `null` los borra). No admite `person_id` ni datos de la persona.

## Reglas de negocio

- La persona debe existir (si no: **422**) y estar activa (si no: **409**); una persona solo puede tener un paciente (409, garantizado también por `UNIQUE` en la base).
- `patient_number`: opcional, normalizado (espacios externos, mayúsculas; letras, dígitos, `. _ / -`), único (409). **No se genera automáticamente**: lo informa el cliente (decisión provisional, ADR-005).
- `notes`: observaciones administrativas (máx. 1000), no historia clínica.
- Desactivar el paciente no desactiva a la persona ni borra datos; desactivar a la persona no modifica a pacientes existentes.
- Dependencia entre módulos: usa `PersonService` (servicio público) y reutiliza el filtro de búsqueda por nombre de `persons`.

## Errores y logs

`PatientNotFoundError` (404), `PatientPersonNotFoundError` (422), `PatientPersonInactiveError` (409), `PatientAlreadyExistsError` (409), `PatientNumberAlreadyExistsError` (409). Eventos `patient.created|updated|status_changed`.

## Pruebas

`tests/integration/test_patients_api.py`.

## Condiciones especiales del paciente (spec 11)

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| GET | `/patients/{id}/special-conditions` | 200 | 404 |
| PUT | `/patients/{id}/special-conditions/{special_condition_id}` | 201 (nueva) / 200 (reemplazo) | 404, 409, 422 |
| PATCH | `/patients/{id}/special-conditions/{special_condition_id}` | 200 | 404, 422 |
| DELETE | `/patients/{id}/special-conditions/{special_condition_id}` | 200 | 404 |

- **Estrategia de escritura:** `PUT` asigna o reemplaza las notas de forma idempotente (`{}` = sin notas); `PATCH` edita solo `notes` (exige que la relación exista; `{"notes": null}` las borra). Notas: máx. 1000 caracteres, no son un diagnóstico.
- Una condición **inactiva** no se puede asignar (409); una relación existente conserva su historial y sus notas pueden seguir editándose.
- No hay listado global de condiciones por paciente: la información clínica solo se consulta por paciente.
- Quitar la relación no borra al paciente ni la condición del catálogo.
