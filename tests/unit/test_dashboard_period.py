from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.modules.dashboard.dashboard_exceptions import DashboardInvalidPeriodError
from app.modules.dashboard.dashboard_period import (
    MAX_BUCKETS,
    add_months,
    bucket_start,
    bucket_starts,
    choose_granularity,
    ensure_series_size,
    resolve_range,
    utc_bounds,
)

TODAY = date(2026, 11, 4)  # miércoles


@pytest.mark.parametrize(
    ("period", "expected"),
    [
        ("current_month", (date(2026, 11, 1), date(2026, 11, 30))),
        ("last_30_days", (date(2026, 10, 6), date(2026, 11, 4))),  # 30 días con hoy incluido
        ("last_6_months", (date(2026, 6, 1), date(2026, 11, 30))),
        ("current_year", (date(2026, 1, 1), date(2026, 12, 31))),
    ],
)
def test_preset_ranges_are_inclusive(period, expected):
    assert resolve_range(period, TODAY, None, None) == expected


def test_custom_range_and_validation():
    assert resolve_range("custom", TODAY, date(2026, 1, 5), date(2026, 1, 5)) == (date(2026, 1, 5), date(2026, 1, 5))
    for start, end in ((None, None), (date(2026, 1, 1), None), (date(2026, 2, 1), date(2026, 1, 1))):
        with pytest.raises(DashboardInvalidPeriodError):
            resolve_range("custom", TODAY, start, end)
    with pytest.raises(DashboardInvalidPeriodError):  # fechas con un periodo predefinido
        resolve_range("current_month", TODAY, date(2026, 1, 1), None)


def test_leap_year_and_year_boundaries():
    assert resolve_range("current_month", date(2028, 2, 10), None, None) == (date(2028, 2, 1), date(2028, 2, 29))
    assert resolve_range("last_6_months", date(2026, 2, 10), None, None) == (date(2025, 9, 1), date(2026, 2, 28))
    assert add_months(date(2026, 1, 31), -1) == date(2025, 12, 1) and add_months(date(2026, 12, 5), 1) == date(2027, 1, 1)


def test_granularity_depends_on_the_range_length():
    assert choose_granularity(date(2026, 11, 1), date(2026, 11, 30)) == "day"
    assert choose_granularity(date(2026, 6, 1), date(2026, 11, 30)) == "week"
    assert choose_granularity(date(2026, 1, 1), date(2026, 12, 31)) == "month"


def test_buckets_are_continuous_and_start_on_monday_or_first_of_month():
    assert bucket_start(date(2026, 11, 4), "week") == date(2026, 11, 2)
    weeks = bucket_starts(date(2026, 11, 4), date(2026, 11, 17), "week")
    assert weeks == [date(2026, 11, 2), date(2026, 11, 9), date(2026, 11, 16)]
    months = bucket_starts(date(2026, 11, 20), date(2027, 2, 3), "month")
    assert months == [date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)]
    assert len(bucket_starts(date(2026, 11, 1), date(2026, 11, 30), "day")) == 30


def test_series_size_is_capped():
    with pytest.raises(DashboardInvalidPeriodError):
        ensure_series_size(date(2020, 1, 1), date(2026, 12, 31), "day")
    ensure_series_size(date(2026, 1, 1), date(2026, 12, 31), "day")
    assert MAX_BUCKETS >= 366


def test_utc_bounds_use_the_clinic_midnight():
    lower, upper = utc_bounds(ZoneInfo("America/Lima"), date(2026, 11, 1), date(2026, 11, 30))
    assert lower == datetime(2026, 11, 1, 5, tzinfo=timezone.utc)  # 00:00 Lima = 05:00Z
    assert upper == datetime(2026, 12, 1, 5, tzinfo=timezone.utc)  # medianoche posterior al último día
    madrid_lower, _ = utc_bounds(ZoneInfo("Europe/Madrid"), date(2026, 11, 1), date(2026, 11, 1))
    assert madrid_lower == datetime(2026, 10, 31, 23, tzinfo=timezone.utc)
