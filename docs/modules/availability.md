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

## Disponibilidad efectiva para citas (spec 22, ADR-008)

```
efectiva = apertura_clínica ∩ (semanal_personal ∪ overrides_personal) − excepciones_personal
apertura_clínica = (semanal_clínica ∪ overrides_clínica) − excepciones_clínica   (unión de clínicas activas)
```

- Los turnos son intervalos independientes: el almuerzo o el cierre no cuentan como tiempo disponible.
- Un override de clínica (apertura extraordinaria) **no habilita a nadie**: el personal necesita horario habitual o override individual compatible.
- Un override individual nunca amplía la apertura de la clínica; el horario individual nunca habilita una clínica cerrada.
- Las excepciones (de clínica o del personal, coincidencia parcial o total) siempre bloquean; una excepción individual solo afecta a su dueño.
- La cita debe caber **completa** en un único intervalo continuo (`interval_fits`).
- Sin clínicas activas no hay disponibilidad. `clinic` no se relaciona con `staff_member`, por lo que se usa la unión de las clínicas activas (**pendiente de confirmar** si habrá sedes por personal).

## Zonas horarias

- Personal: `APP_TIMEZONE` (por defecto `America/Lima`).
- Clínica: su propia `clinic.time_zone`.

## API pública

`staff_intervals` (solo datos del personal), `clinic_intervals`, `open_clinic_intervals`, `effective_staff_intervals`, `is_within_staff_schedule` (usa la disponibilidad efectiva), `has_conflicting_appointment` (respeta `BLOCKING_STATUSES`, detecta cualquier solapamiento y excluye la cita en reprogramación). No expone endpoints HTTP.

## Pruebas

`tests/integration/test_availability.py`.

## Búsqueda de huecos libres (spec 30)

`availability/slot_search_service.py` (`SlotSearchService.find_free_slots`) lista los inicios posibles cada `step_minutes`, alineados a la hora local, cuya duración completa cabe en la disponibilidad efectiva del personal (`AvailabilityService.effective_staff_intervals`) una vez descontadas las citas `pending` y `confirmed`. No sustituye la validación: `AppointmentService.create` sigue decidiendo si un hueco es reservable. Lo usa el agente conversacional (ver [agent.md](agent.md)).
