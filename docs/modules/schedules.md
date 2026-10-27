# Módulo `schedules`

## Propósito

Horarios semanales recurrentes de clínica y personal (specs 13 y 14), excepciones (spec 15) y modificaciones puntuales (spec 16). Solo administra datos: la disponibilidad se calcula en [`availability`](availability.md).

## Persistencia

`clinic_schedule`, `staff_schedule`, `schedule_exception`, `schedule_override` (modelo original, sin cambios de esquema). Las fechas-hora `TIMESTAMPTZ` se guardan y devuelven en UTC (`UTCDateTime`); la entrada exige zona horaria y se normaliza a UTC.

## Endpoints (prefijo `/api/v1`)

| Método | Ruta | Éxito | Errores |
|---|---|---|---|
| POST/GET | `/clinics/{clinic_id}/schedules` | 201 / 200 | 404, 409, 422 |
| GET/PATCH | `/clinics/{clinic_id}/schedules/{schedule_id}` | 200 | 404, 409, 422 |
| PATCH | `/clinics/{clinic_id}/schedules/{schedule_id}/status` | 200 | 404, 409 |
| POST/GET | `/staff-members/{staff_member_id}/schedules` | 201 / 200 | 404, 409, 422 |
| GET/PATCH | `/staff-members/{staff_member_id}/schedules/{schedule_id}` | 200 | 404, 409, 422 |
| PATCH | `/staff-members/{staff_member_id}/schedules/{schedule_id}/status` | 200 | 404, 409 |
| POST/GET | `/schedule-exceptions` | 201 / 200 | 422 |
| GET/PATCH | `/schedule-exceptions/{exception_id}` | 200 | 404, 422 |
| POST/GET | `/schedule-overrides` | 201 / 200 | 409, 422 |
| GET/PATCH | `/schedule-overrides/{override_id}` | 200 | 404, 409, 422 |
| PATCH | `/schedule-overrides/{override_id}/status` | 200 | 404, 409 |

No hay `DELETE` (las specs recomiendan conservar el historial): los horarios y overrides se desactivan; las excepciones no tienen cancelación porque exigiría un cambio de esquema.

## Reglas

- **Horarios semanales:** `day_of_week` 1=lunes … 7=domingo; `starts_at < ends_at` (no cruzan medianoche); `valid_until >= valid_from` (o `null`). Se rechazan (409) solapamientos con otro horario **activo** del mismo dueño y día cuando horas y vigencias se intersectan; se permiten varios tramos no solapados (los contiguos no se solapan). Reactivar un horario repite la comprobación. Un horario inactivo no participa en la disponibilidad. No se crean horarios al crear clínica o personal.
- **Excepciones:** exactamente uno de `clinic_id`/`staff_member_id` (existente; si no, 422); `exception_type` ∈ `closure`, `absence`, `maintenance`, `other` (lista cerrada propuesta por la spec); intervalo con zona horaria y `ends_at > starts_at`. Al cambiar objetivo o intervalo se revalida todo. El filtro por rango devuelve las que **solapan** el rango. Solo bloquean.
- **Overrides:** mismo objetivo único; intervalos puntuales que agregan disponibilidad; el objetivo no se puede cambiar; los activos solapados del mismo objetivo se rechazan (409, recomendación de la spec); no sirven para representar ausencias.
- Violaciones de unicidad de intervalo se resuelven en la aplicación; no hay restricción de exclusión en la base.

## Errores

`schedule_errors.py`: `ScheduleNotFoundError`, `ScheduleOverlapError` (409), `InvalidScheduleError` (422), `ScheduleTargetNotFoundError` (422), `ScheduleExceptionNotFoundError`, `ScheduleOverrideNotFoundError`, `ScheduleOverrideOverlapError` (409).

## Pruebas

`test_weekly_schedules_api.py` (clínica y personal), `test_schedule_exceptions_api.py`, `test_schedule_overrides_api.py`.
