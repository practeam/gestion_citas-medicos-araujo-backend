# Módulo `dashboard`

## Propósito

Indicadores y gráficas de pacientes y citas (spec 24). Es de **solo lectura**: no tiene tablas ni escribe datos. Agrega `patient` y `appointment` con su propio repositorio y usa `ClinicService` (zona horaria) y las constantes de estado de `appointments`.

```
modules/dashboard/
├── dashboard_router.py            # GET /dashboard
├── dashboard_dependencies.py
├── dashboard_exceptions.py        # DashboardInvalidPeriodError (422)
├── dashboard_period.py            # periodos, rangos inclusivos, agrupaciones (funciones puras)
├── schemas/                       # dashboard_request.py (filtros), dashboard_response.py
├── repositories/
│   ├── dashboard_repository.py    # agregaciones en la base de datos
│   └── sql_functions.py           # local_bucket: date_trunc(... AT TIME ZONE ...)
└── services/dashboard_service.py
```

## Endpoint

`GET /api/v1/dashboard` — JWT + permiso `dashboard.read` (401 / 403). Un solo endpoint devuelve las cuatro tarjetas y los cinco gráficos para evitar consultas repetidas. El contrato completo está en OpenAPI (`/docs`).

| Parámetro | Descripción |
|---|---|
| `period` | `current_month` (por defecto), `last_30_days`, `last_6_months`, `current_year`, `custom` |
| `start_date`, `end_date` | Solo con `period=custom` (ambas obligatorias, `end_date ≥ start_date`); son fechas locales de la clínica |
| `group_by` | `day`, `week` o `month` para las gráficas de evolución; si se omite se elige por la longitud del rango |

Errores: 422 si el periodo es inválido (faltan fechas con `custom`, fechas con un periodo predefinido, `end_date < start_date`, o el rango genera más de 400 puntos).

### Respuesta (`data.result`)

| Campo | Contenido |
|---|---|
| `period` | `period`, `start_date`, `end_date`, `time_zone`, `today`, `granularity` efectivos |
| `cards` | `total_patients`, `new_patients`, `total_appointments`, `appointments_today` |
| `appointments_evolution`, `patients_evolution` | Gráfico de líneas: `[{period_start, count}]` según `granularity` |
| `appointments_by_status` | Gráfico circular: siempre los 4 estados (`pending`, `confirmed`, `completed`, `cancelled`) con `label`, `count` y `percentage` |
| `patients_by_month`, `appointments_by_month` | Gráfico de barras mensual: `[{period_start (primer día del mes), count}]` |

## Reglas

- **Rango inclusivo en la zona horaria de la clínica:** primer y último día completos (medianoche local a medianoche local siguiente). Internamente se filtra con `>= inicio` y `< fin` en UTC.
- **Periodos:** `current_month` y `current_year` abarcan el mes/año calendario **completo** (las citas futuras ya están programadas); `last_30_days` son 30 días terminando hoy e incluyéndolo; `last_6_months` son los 6 meses calendario que terminan en el actual (decisión provisional, **pendiente de confirmar**).
- **Tarjetas:** `total_patients` cuenta `registered_at` hasta el fin del periodo (todos los pacientes, activos o no); `new_patients` los registrados dentro del periodo; `total_appointments` las citas con `starts_at` en el periodo, **todos los estados**; `appointments_today` las del día actual de la clínica, independiente del periodo.
- **Estados:** solo citas del periodo; los estados sin citas aparecen con 0; el porcentaje es 0 si no hay citas.
- **Continuidad:** las series incluyen todos los intervalos del rango (cero si no hay datos). Con `week` el intervalo empieza el lunes (semana ISO) y con `month` el día 1; el primero puede empezar antes del rango, pero solo cuenta datos dentro de él.
- **Zona horaria:** `clinic.time_zone` de la **primera clínica activa** (por `id`) porque `clinic` no se relaciona con pacientes ni citas (ADR-010); sin clínica activa o con una zona inválida, `APP_TIMEZONE`.

## Consultas e índices

Todo se calcula en PostgreSQL, sin JOIN (no hay duplicados) ni N+1: un máximo de 7 consultas por solicitud (pacientes en una sola con `COUNT(*) FILTER`, estados, hoy y las series; la mensual se reutiliza si la agrupación ya es mensual). Se reutilizan los filtros por rango y se añadieron dos índices (migración `0004`):

| Índice | Justificación |
|---|---|
| `ix_appointment_starts_at_status` (`starts_at`, `status`) | Los índices existentes de `appointment` empiezan por `staff_member_id` o `patient_id`; los rangos y el conteo por estado solo filtran por `starts_at`. |
| `ix_patient_registered_at` (`registered_at`) | `patient.registered_at` no tenía índice. |

## Pruebas

`tests/unit/test_dashboard_period.py` (periodos, rangos, bisiestos, agrupaciones, límites UTC) y `tests/integration/test_dashboard_api.py` (agregaciones, límites de día/mes con zona horaria, estados, series continuas, sin datos, validación, JWT/RBAC y OpenAPI). SQLite emula `date_trunc ... AT TIME ZONE` con una función Python registrada en la conexión (`register_sqlite_functions`); en PostgreSQL se usa SQL nativo (verificado manualmente con la base real).
