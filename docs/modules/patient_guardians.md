# Módulo `patient_guardians`

## Propósito

Asociar personas existentes como **apoderados** de pacientes (spec 27). Un paciente puede tener varios apoderados, una persona puede ser apoderada de varios pacientes (con un parentesco distinto en cada uno) y una misma persona puede ser a la vez paciente y apoderada. Es un módulo nuevo: no modifica los módulos `patients` ni `persons`; los reutiliza.

```
modules/patient_guardians/
├── patient_guardian_router.py        # 6 endpoints
├── patient_guardian_dependencies.py
├── patient_guardian_exceptions.py
├── patient_guardian_constants.py     # GuardianRelationship (enum)
├── models/patient_guardian_model.py
├── schemas/patient_guardian_schemas.py
├── repositories/patient_guardian_repository.py
└── services/patient_guardian_service.py
```

## Persistencia

Tabla `patient_guardian` (migración `0006`): `id`, `patient_id` → `patient`, `person_id` → `person` (ambas `RESTRICT`), `relationship`, `created_at`, `updated_at`.

- `UNIQUE (patient_id, person_id)` (`uq_patient_guardian_patient_id_person_id`): garantiza en la base de datos que una persona no sea apoderada dos veces del mismo paciente; la aplicación además lo valida (409) y traduce la violación concurrente a 409.
- Índice `ix_patient_guardian_person_id` para `GET /persons/{id}/patients` (la restricción única ya sirve para buscar por paciente).
- `relationship` es un **ENUM portable**: `VARCHAR(30)` con `CHECK` (`ck_patient_guardian_relationship`), mapeado al `enum` de Python `GuardianRelationship`. Se eligió en vez de un tipo `ENUM` nativo de PostgreSQL para funcionar igual en SQLite (pruebas) y evitar `ALTER TYPE` al añadir valores (ADR-012).
- No se duplican nombres, documentos, teléfonos, correos ni direcciones, y no hay roles ni permisos en la tabla: los datos personales se leen siempre de `person`.

Valores de `relationship`: `mother` (Madre), `father` (Padre), `brother` (Hermano), `sister` (Hermana), `grandfather` (Abuelo), `grandmother` (Abuela), `uncle` (Tío), `aunt` (Tía), `husband` (Esposo), `wife` (Esposa), `son` (Hijo), `daughter` (Hija), `legal_guardian` (Tutor legal), `other` (Otro: no implica ningún parentesco específico).

## Endpoints (rutas completas, sin prefijo propio)

JWT obligatorio y envoltorio común (Skill 02). El contrato detallado está en OpenAPI (`/docs`).

| Método | Ruta | Permiso | Éxito | Errores |
|---|---|---|---|---|
| POST | `/patients/{patient_id}/guardians` | `patient_guardian.create` | 201 | 401, 403, 404, 409, 422 |
| GET | `/patients/{patient_id}/guardians` | `patient_guardian.read` | 200 | 401, 403, 404, 422 |
| GET | `/patients/{patient_id}/guardians/{guardian_id}` | `patient_guardian.read` | 200 | 401, 403, 404, 422 |
| PATCH | `/patients/{patient_id}/guardians/{guardian_id}` | `patient_guardian.update` | 200 | 401, 403, 404, 422 |
| DELETE | `/patients/{patient_id}/guardians/{guardian_id}` | `patient_guardian.delete` | 200 | 401, 403, 404, 422 |
| GET | `/persons/{person_id}/patients` | `patient_guardian.read` | 200 | 401, 403, 404, 422 |

- `guardian_id` es el **`id` de la asociación**, no el de la persona. Una asociación de otro paciente responde 404.
- **POST:** cuerpo `{person_id, relationship}` (ambos obligatorios; el paciente va en la ruta). Rechaza campos no declarados (`id`, `patient_id`, `created_at`, datos personales…).
- **PATCH:** solo `relationship` (obligatorio); `id`, `patient_id`, `person_id` y las fechas no son editables.
- **DELETE:** devuelve la asociación eliminada. No borra al paciente, a la persona ni sus otras asociaciones.
- **Listado de apoderados:** filtros `name` (nombres/apellidos, igual que pacientes), `document_number` (coincidencia exacta normalizada), `is_active` (estado de la persona), `sort_by` (`id`, `created_at`, `relationship`, `last_name`), `order` y paginación. Un paciente sin apoderados devuelve una lista vacía (no son obligatorios).
- **Pacientes de un apoderado:** `is_active` (estado del paciente), `sort_by` (`id`, `created_at`, `last_name`), `order` y paginación.

## Reglas

- **POST:** el paciente debe existir (404) y estar activo (409); la persona debe existir (422, referencia en el cuerpo) y estar activa (409); la pareja no puede repetirse (409, también con otro parentesco).
- Desactivar la persona o el paciente **no elimina** sus asociaciones: se siguen consultando (con `is_active`), editando y eliminando.
- No se crean personas ni pacientes desde este módulo.
- **Privacidad:** las respuestas del apoderado incluyen `PersonSummary` (nombre, documento y estado), igual que pacientes y personal. La lista de pacientes de un apoderado usa un resumen del paciente **sin `notes`** (pueden contener datos sensibles). Los logs llevan solo identificadores (`patient_id`, `person_id`, `guardian_id`), nunca nombres ni documentos.
- Pendiente de confirmar: la spec no prohíbe que una persona sea apoderada de su propio registro de paciente; no se valida.

## Dependencias

Usa `PatientService`, `PersonService`, el helper de búsqueda `apply_name_search` de `persons` y los schemas `PersonSummary` y `PageResult`. No duplica ninguna regla de esos módulos.

## Errores y logs

`patient_guardian_exceptions.py`: `PatientGuardianNotFoundError` (404), `GuardianPersonNotFoundError` (422), `GuardianPatientInactiveError`, `GuardianPersonInactiveError`, `GuardianAlreadyAssignedError` (409). Eventos: `patient_guardian.created`, `patient_guardian.updated`, `patient_guardian.removed`.

## Pruebas

`tests/integration/test_patient_guardians_api.py`: asociación válida y los 14 parentescos, paciente/persona inexistentes o inactivos, duplicados, payloads inválidos, relación N:M, paciente y apoderado a la vez, filtros/orden/paginación, edición, eliminación sin efectos laterales, conservación del historial, no duplicación de datos, integridad en la base de datos (única, `CHECK`, claves foráneas, `RESTRICT`) y JWT/permisos. También `test_database_schema.py` y `test_migrations.py`.
