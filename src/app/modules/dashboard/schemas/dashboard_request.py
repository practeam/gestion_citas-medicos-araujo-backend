from datetime import date

from fastapi import Query

from app.modules.dashboard.dashboard_period import Granularity, PeriodKind


class DashboardFilters:
    """Filtros temporales del dashboard (fechas locales de la clínica, rango inclusivo)."""

    def __init__(
        self,
        period: PeriodKind = Query(
            default="current_month",
            description="Periodo: `current_month`, `last_30_days`, `last_6_months`, `current_year` o `custom`",
        ),
        start_date: date | None = Query(default=None, description="Primer día (solo con `period=custom`)"),
        end_date: date | None = Query(default=None, description="Último día, incluido (solo con `period=custom`)"),
        group_by: Granularity | None = Query(
            default=None,
            description="Agrupación de las gráficas de evolución; si se omite se elige según la longitud del rango",
        ),
    ) -> None:
        self.period = period
        self.start_date = start_date
        self.end_date = end_date
        self.group_by = group_by
