# Módulo `availability`

## Propósito

Único lugar donde se calcula la disponibilidad (`AvailabilityService`), para no duplicar el algoritmo en los endpoints de horarios ni de citas.

## Algoritmo (precedencia de la spec 16)

Para un dueño (personal o clínica) y una ventana de tiempo:

1. Horarios semanales activos y vigentes → intervalos en UTC (hora local convertida con la zona horaria).
2. `+` overrides activos del dueño.
3. `−` excepciones del dueño (tienen prioridad sobre los overrides; solapamientos parciales incluidos).
4. Recorte a la ventana. Después, para citas: `−` citas que bloquean agenda (`pending`, `confirmed`).

Una cita cabe solo si **toda** su duración queda dentro de un único intervalo libre.

## Zonas horarias y la clínica (ADR-006)

- Personal: `APP_TIMEZONE` (por defecto `America/Lima`).
- Clínica: su propia `clinic.time_zone` (`clinic_intervals`).
- **`clinic` no se relaciona con `staff_member` ni con `appointment`** en el modelo, por lo que no se intersecta la disponibilidad del personal con la de la clínica ni se aplican excepciones de clínica a las citas. Los datos de la clínica se administran y pueden consultarse con `clinic_intervals`, pero no condicionan las citas.

## API pública

`staff_intervals`, `clinic_intervals`, `is_within_staff_schedule`, `has_conflicting_appointment`. No expone endpoints HTTP.

## Pruebas

`tests/integration/test_availability.py`.
