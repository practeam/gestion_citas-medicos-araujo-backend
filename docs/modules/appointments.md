# Módulo `appointments`

## Propósito

Citas de un paciente con un miembro del personal (spec 17) y sus detalles de procedimientos (spec 18).

## Persistencia

`appointment` y `appointment_detail` (modelo original, más `appointment.source`, spec 32, migración `0012`). `starts_at`/`ends_at` se guardan como instante UTC.

## Endpoints (prefijo `/api/v1`)

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST | `/appointments` | 201 | 409, 422 |
| GET | `/appointments` | 200 | 422 |
| GET | `/appointments/{appointment_id}` | 200 | 404 |
| PATCH | `/appointments/{appointment_id}` | 200 | 404, 409, 422 |
| PATCH | `/appointments/{appointment_id}/status` | 200 | 404, 409, 422 |
| GET | `/patients/{patient_id}/appointments` | 200 | 404 |
| GET | `/staff-members/{staff_member_id}/appointments` | 200 | 404 |
| GET/POST | `/appointments/{appointment_id}/details` | 200 / 201 | 404, 409, 422 |
| PATCH/DELETE | `/appointments/{appointment_id}/details/{detail_id}` | 200 | 404, 409, 422 |

Listados: `status`, `source`, `starts_from`/`starts_to` (con zona horaria), `patient_id`, `staff_member_id`, `sort_by` (`id`, `starts_at`, `created_at`), paginación. No existe `DELETE` de citas: se cancelan.

## Validaciones de una cita nueva

Paciente y personal deben existir (422); paciente, su persona, el personal, su persona activas y `employment_status = active` (409); `ends_at > starts_at` y zona horaria obligatoria (422); intervalo completo dentro de la disponibilidad **efectiva** (clínica abierta ∩ horario/override del personal − excepciones; 409, ver [availability.md](availability.md)); sin solapamiento con citas `pending` o `confirmed` del mismo personal (409). El cliente no envía `id`, estado ni marcas de tiempo. Estado inicial: `pending`.

## Concurrencia

Crear o reprogramar toma primero un bloqueo sobre la fila del `staff_member` (`SELECT ... FOR UPDATE`) y luego comprueba disponibilidad y solapamiento dentro de la misma transacción; la segunda reserva simultánea espera y ve la primera. Si cambia el personal se bloquean el anterior y el nuevo en orden ascendente de ID. Si solo cambia `reason` no se recalcula la disponibilidad. Una transición que vuelva a ocupar agenda (hoy no existe ninguna) aplicaría el mismo bloqueo y validación. Los detalles (`appointment_detail`) bloquean la fila de la cita (`get_locked`) antes de sumar duraciones en `create`, `update` y `remove`. **Solo está probado con SQLite** (hilos con `BEGIN IMMEDIATE`); el bloqueo de PostgreSQL no se ha probado. Como refuerzo recomendado (no aplicado) se puede añadir una restricción de exclusión `EXCLUDE USING gist` sobre `(staff_member_id, tstzrange(starts_at, ends_at))` para estados bloqueantes (requiere `btree_gist`).

## Estados

| Desde | Permitido |
|---|---|
| `pending` | `confirmed`, `cancelled` |
| `confirmed` | `completed`, `cancelled` |
| `completed`, `cancelled` | ninguno |

`pending` y `confirmed` bloquean agenda (valor por defecto de la spec; **pendiente de confirmar** que `pending` deba bloquear). Las completadas y canceladas no se editan ni se reactivan; para volver a agendar se crea una cita nueva. `PATCH /appointments/{id}` no cambia el estado.

## Origen (spec 32)

`source` indica quién registró la cita: `whatsapp` (el paciente, por el asistente) o `staff` (el personal, por la API). Lo fija el código: el cliente no puede enviarlo (422) y no cambia al confirmar ni reprogramar. Las citas de WhatsApp nacen `pending` y el personal las confirma:

```
GET   /api/v1/appointments?status=pending&source=whatsapp    # por confirmar
PATCH /api/v1/appointments/{id}/status  {"status": "confirmed"}
```

Las citas anteriores a la migración quedan en `staff`, también las que agendó el asistente, porque no se guardaba su origen.

## Reprogramación

`PATCH` con horario o personal nuevo recalcula disponibilidad y solapamiento **excluyendo la propia cita**, en una sola transacción; si falla no cambia nada. Cambiar de personal valida al nuevo. No se acorta la cita por debajo de la suma de sus detalles (409). No hay tabla de auditoría de cambios.

## Detalles de la cita (spec 18)

- `duration_minutes` es la duración **total de la línea** (`procedure.base_duration_minutes * quantity`); `unit_price` es el precio **por unidad**; el importe de línea (`line_amount`) se calcula en la respuesta y no se persiste.
- Precio y duración son *snapshots*: cambiar el catálogo no altera detalles existentes; al cambiar `quantity` se recalcula con la duración por unidad del snapshot (una sola multiplicación).
- `unit_price` es opcional; si se envía debe ser igual al precio base (**no se permiten precios negociados**; decisión pendiente). `duration_minutes` no se acepta del cliente.
- Procedimiento inexistente: 422; inactivo: 409. Importes con `Decimal`, no negativos, máx. 2 decimales.
- La suma de las duraciones de los detalles no puede superar la duración reservada (409). El intervalo de la cita **no** se recalcula automáticamente (decisión pendiente).
- En citas `completed` o `cancelled` los detalles solo se consultan (409 al modificar o borrar).
- El catálogo de procedimientos se administra en el módulo `procedures` (ver [procedures.md](procedures.md)); aquí se lee con `ProcedureService`.

## Disponibilidad y la clínica (spec 22, ADR-008)

La disponibilidad se delega en `AvailabilityService` (no se duplica aquí) e incluye la apertura de la clínica, que sustituye al criterio de ADR-006. Como `clinic` no se relaciona con el personal, se usa la unión de las clínicas activas; sin ninguna clínica abierta en el intervalo, la cita se rechaza. Las pruebas de horarios están en `test_appointments_api.py` y `test_availability.py`.

## Errores

`appointment_exceptions.py` y `appointment_detail_exceptions.py`.

## Pruebas

`test_appointments_api.py`, `test_appointments_concurrency.py`, `test_appointment_details_api.py`.
