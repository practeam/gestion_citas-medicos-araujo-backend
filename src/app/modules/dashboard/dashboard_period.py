"""Cálculo puro de periodos, rangos inclusivos en la zona horaria de la clínica y agrupaciones temporales."""

from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from app.modules.dashboard.dashboard_exceptions import DashboardInvalidPeriodError

PeriodKind = Literal["current_month", "last_30_days", "last_6_months", "current_year", "custom"]
Granularity = Literal["day", "week", "month"]

MAX_BUCKETS = 400  # tope de puntos por serie para acotar el tamaño de la respuesta


def first_of_month(day: date) -> date:
    return day.replace(day=1)


def last_of_month(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def add_months(day: date, months: int) -> date:
    """Primer día del mes resultante de sumar `months` meses (puede ser negativo) al mes de `day`."""
    index = day.year * 12 + (day.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


def resolve_range(
    period: PeriodKind, today: date, start_date: date | None, end_date: date | None
) -> tuple[date, date]:
    """Rango **inclusivo** de fechas locales de la clínica.

    `current_month` y `current_year` abarcan el mes/año calendario completo (las citas futuras del
    mes ya están programadas); `last_30_days` termina hoy e incluye hoy; `last_6_months` abarca los 6
    meses calendario que terminan en el actual.
    """
    if period == "custom":
        if start_date is None or end_date is None:
            raise DashboardInvalidPeriodError("El rango personalizado requiere start_date y end_date")
        if end_date < start_date:
            raise DashboardInvalidPeriodError("end_date no puede ser anterior a start_date")
        return start_date, end_date
    if start_date is not None or end_date is not None:
        raise DashboardInvalidPeriodError("start_date y end_date solo se admiten con period=custom")
    if period == "current_month":
        return first_of_month(today), last_of_month(today)
    if period == "last_30_days":
        return today - timedelta(days=29), today
    if period == "last_6_months":
        return add_months(today, -5), last_of_month(today)
    return date(today.year, 1, 1), date(today.year, 12, 31)  # current_year


def choose_granularity(start: date, end: date) -> Granularity:
    days = (end - start).days + 1
    if days <= 62:
        return "day"
    if days <= 190:
        return "week"
    return "month"


def bucket_start(day: date, granularity: Granularity) -> date:
    if granularity == "day":
        return day
    if granularity == "week":
        return day - timedelta(days=day.weekday())  # semana ISO: empieza el lunes
    return first_of_month(day)


def bucket_starts(start: date, end: date, granularity: Granularity) -> list[date]:
    """Inicio de cada intervalo que toca el rango, sin huecos (el primero puede empezar antes del rango)."""
    current, result = bucket_start(start, granularity), []
    while current <= end:
        result.append(current)
        if granularity == "day":
            current += timedelta(days=1)
        elif granularity == "week":
            current += timedelta(days=7)
        else:
            current = add_months(current, 1)
    return result


def ensure_series_size(start: date, end: date, granularity: Granularity) -> None:
    if len(bucket_starts(start, end, granularity)) > MAX_BUCKETS:
        raise DashboardInvalidPeriodError(
            f"El rango genera más de {MAX_BUCKETS} puntos; acórtelo o use una agrupación mayor"
        )


def utc_bounds(tz: ZoneInfo, start: date, end: date) -> tuple[datetime, datetime]:
    """[inicio, fin) en UTC: medianoche local del primer día hasta la medianoche local posterior al último."""
    lower = datetime.combine(start, time.min, tzinfo=tz).astimezone(timezone.utc)
    upper = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    return lower, upper
