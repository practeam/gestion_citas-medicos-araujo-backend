from datetime import date

from pydantic import BaseModel, Field

from app.modules.dashboard.dashboard_period import Granularity, PeriodKind


class DashboardPeriod(BaseModel):
    period: PeriodKind
    start_date: date = Field(description="Primer día del rango (fecha local de la clínica)")
    end_date: date = Field(description="Último día del rango, incluido")
    time_zone: str = Field(description="Zona horaria de la clínica usada para los cortes de día, semana y mes")
    today: date = Field(description="Fecha actual en la zona horaria de la clínica")
    granularity: Granularity = Field(description="Agrupación de las gráficas de evolución")


class DashboardCards(BaseModel):
    total_patients: int = Field(ge=0, description="Pacientes registrados hasta el fin del periodo")
    new_patients: int = Field(ge=0, description="Pacientes registrados dentro del periodo")
    total_appointments: int = Field(ge=0, description="Citas del periodo (todos los estados)")
    appointments_today: int = Field(ge=0, description="Citas de hoy (todos los estados), independiente del periodo")


class TimeSeriesPoint(BaseModel):
    period_start: date = Field(description="Inicio local del día, semana (lunes) o mes")
    count: int = Field(ge=0)


class StatusSlice(BaseModel):
    status: str
    label: str
    count: int = Field(ge=0)
    percentage: float = Field(ge=0, le=100, description="Porcentaje sobre el total del periodo (0 si no hay citas)")


class DashboardResult(BaseModel):
    period: DashboardPeriod
    cards: DashboardCards
    appointments_evolution: list[TimeSeriesPoint] = Field(description="Gráfico de líneas, según `period.granularity`")
    patients_evolution: list[TimeSeriesPoint] = Field(description="Gráfico de líneas, según `period.granularity`")
    appointments_by_status: list[StatusSlice] = Field(description="Gráfico circular: siempre los cuatro estados")
    patients_by_month: list[TimeSeriesPoint] = Field(description="Gráfico de barras mensual")
    appointments_by_month: list[TimeSeriesPoint] = Field(description="Gráfico de barras mensual")
