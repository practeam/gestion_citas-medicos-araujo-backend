"""Dashboard (spec 24): agregaciones, rangos inclusivos, zona horaria, estados y casos sin datos."""

from datetime import date, datetime, timedelta, timezone

import pytest

from app.modules.appointments.models.appointment_model import Appointment
from app.modules.dashboard.services import dashboard_service
from app.modules.patients.models.patient_model import Patient
from tests.integration.auth_helpers import bearer, make_user, token_for
from tests.integration.helpers import (
    assert_error,
    make_clinic,
    make_patient,
    make_staff,
    ok,
    set_clinic_time_zone,
)

URL = "/api/v1/dashboard"
NOW = datetime(2026, 11, 4, 17, 0, tzinfo=timezone.utc)  # miércoles 4 de noviembre, 12:00 en Lima


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(dashboard_service, "_utc_now", lambda: NOW)


def set_registered_at(session_factory, patient_id: int, moment: str) -> None:
    with session_factory() as session:
        session.get(Patient, patient_id).registered_at = utc(moment)
        session.commit()


def add_appointment(session_factory, patient_id: int, staff_id: int, start: str, status: str) -> None:
    with session_factory() as session:
        starts_at = utc(start)
        session.add(
            Appointment(
                patient_id=patient_id, staff_member_id=staff_id, starts_at=starts_at,
                ends_at=starts_at + timedelta(minutes=30), status=status,
            )  # fmt: skip
        )
        session.commit()


@pytest.fixture
def data(client, session_factory):
    """Pacientes y citas alrededor de los límites de noviembre de 2026 en Lima (UTC-5)."""
    for moment in (
        "2026-10-15T15:00:00Z",  # octubre
        "2026-11-02T15:00:00Z",  # 2 de noviembre
        "2026-12-01T04:59:00Z",  # 30 nov 23:59 en Lima (ya es diciembre en UTC)
        "2026-12-01T05:00:00Z",  # 1 dic 00:00 en Lima: fuera de noviembre
        "2026-11-01T04:59:00Z",  # 31 oct 23:59 en Lima (ya es noviembre en UTC)
    ):
        set_registered_at(session_factory, make_patient(client), moment)
    patient, staff = make_patient(client), make_staff(client)
    set_registered_at(session_factory, patient, "2020-01-01T00:00:00Z")
    for start, status in (
        ("2026-11-04T14:00:00Z", "pending"),  # hoy 09:00
        ("2026-11-04T21:00:00Z", "confirmed"),  # hoy 16:00
        ("2026-11-05T15:00:00Z", "completed"),
        ("2026-11-01T05:30:00Z", "cancelled"),  # 1 nov 00:30 en Lima
        ("2026-11-01T04:30:00Z", "pending"),  # 31 oct 23:30 en Lima: fuera de noviembre
        ("2026-12-01T04:59:00Z", "confirmed"),  # 30 nov 23:59 en Lima
        ("2026-12-01T05:00:00Z", "pending"),  # 1 dic 00:00 en Lima: fuera
    ):
        add_appointment(session_factory, patient, staff, start, status)
    return {"patient": patient, "staff": staff}


def dashboard(client, **params):
    return ok(client.get(URL, params=params))


def by_date(points) -> dict[str, int]:
    return {p["period_start"]: p["count"] for p in points if p["count"]}


# --- sin información ---------------------------------------------------------------------------


def test_empty_database_returns_zeros_and_continuous_series(client):
    result = dashboard(client)
    assert result["period"] == {
        "period": "current_month", "start_date": "2026-11-01", "end_date": "2026-11-30",
        "time_zone": "America/Lima", "today": "2026-11-04", "granularity": "day",
    }  # fmt: skip
    assert result["cards"] == {"total_patients": 0, "new_patients": 0, "total_appointments": 0, "appointments_today": 0}
    assert len(result["appointments_evolution"]) == len(result["patients_evolution"]) == 30
    assert all(p["count"] == 0 for p in result["appointments_evolution"] + result["patients_evolution"])
    assert [s["status"] for s in result["appointments_by_status"]] == ["pending", "confirmed", "completed", "cancelled"]
    assert all(s["count"] == 0 and s["percentage"] == 0 for s in result["appointments_by_status"])
    assert result["patients_by_month"] == [{"period_start": "2026-11-01", "count": 0}]
    assert result["appointments_by_month"] == [{"period_start": "2026-11-01", "count": 0}]


# --- tarjetas ----------------------------------------------------------------------------------


def test_cards_for_the_current_month(client, data):
    cards = dashboard(client)["cards"]
    # Pacientes hasta el fin de noviembre (Lima): 2020 + oct 15 + nov 2 + nov 30 + oct 31 = 5; nuevos: nov 2 y nov 30.
    assert cards["total_patients"] == 5 and cards["new_patients"] == 2
    assert cards["total_appointments"] == 5  # excluye 31 oct 23:30 y 1 dic 00:00 hora Lima
    assert cards["appointments_today"] == 2  # hoy, todos los estados


def test_appointments_today_does_not_depend_on_the_selected_period(client, data):
    assert dashboard(client, period="current_year")["cards"]["appointments_today"] == 2
    cards = dashboard(client, period="custom", start_date="2026-01-01", end_date="2026-01-31")["cards"]
    assert cards["appointments_today"] == 2 and cards["total_appointments"] == 0


def test_total_patients_counts_until_the_end_of_the_period(client, data):
    cards = dashboard(client, period="custom", start_date="2026-10-01", end_date="2026-10-31")["cards"]
    assert cards["total_patients"] == 3 and cards["new_patients"] == 2  # 2020, oct 15 y oct 31 23:59
    cards = dashboard(client, period="custom", start_date="2018-01-01", end_date="2018-12-31")["cards"]
    assert cards == {"total_patients": 0, "new_patients": 0, "total_appointments": 0, "appointments_today": 2}
    # El paciente registrado el 1 ene 2020 00:00 UTC es del 31 dic 2019 en Lima.
    cards = dashboard(client, period="custom", start_date="2019-12-31", end_date="2019-12-31")["cards"]
    assert cards["total_patients"] == 1 and cards["new_patients"] == 1


# --- rangos inclusivos y periodos --------------------------------------------------------------


def test_custom_range_is_inclusive_on_both_ends(client, data):
    one_day = dashboard(client, period="custom", start_date="2026-11-04", end_date="2026-11-04")
    assert one_day["cards"]["total_appointments"] == 2  # 09:00 y 16:00 del mismo día
    two_days = dashboard(client, period="custom", start_date="2026-11-04", end_date="2026-11-05")
    assert two_days["cards"]["total_appointments"] == 3
    last_day = dashboard(client, period="custom", start_date="2026-11-30", end_date="2026-11-30")
    assert last_day["cards"]["total_appointments"] == 1  # 23:59 hora Lima
    assert last_day["cards"]["new_patients"] == 1


def test_preset_periods(client, data):
    last_30 = dashboard(client, period="last_30_days")
    assert (last_30["period"]["start_date"], last_30["period"]["end_date"]) == ("2026-10-06", "2026-11-04")
    assert last_30["cards"]["total_appointments"] == 4  # 31 oct, 1 nov y las 2 de hoy; las del 5 y 30 nov no entran
    assert len(last_30["appointments_evolution"]) == 30
    six_months = dashboard(client, period="last_6_months")
    assert (six_months["period"]["start_date"], six_months["period"]["end_date"]) == ("2026-06-01", "2026-11-30")
    assert six_months["period"]["granularity"] == "week" and six_months["cards"]["total_appointments"] == 6
    year = dashboard(client, period="current_year")
    assert year["period"]["granularity"] == "month" and len(year["appointments_by_month"]) == 12
    # El año completo incluye el 1 dic 00:00 hora Lima (cita y paciente que quedan fuera de noviembre).
    assert year["cards"]["total_appointments"] == 7 and year["cards"]["new_patients"] == 5


# --- series y gráficos -------------------------------------------------------------------------


def test_evolution_series_group_by_local_day(client, data):
    result = dashboard(client)
    assert by_date(result["appointments_evolution"]) == {
        "2026-11-01": 1, "2026-11-04": 2, "2026-11-05": 1, "2026-11-30": 1,
    }  # fmt: skip
    assert by_date(result["patients_evolution"]) == {"2026-11-02": 1, "2026-11-30": 1}


def test_evolution_series_group_by_week_starts_on_monday(client, data):
    result = dashboard(client, group_by="week")
    assert result["period"]["granularity"] == "week"
    starts = [p["period_start"] for p in result["appointments_evolution"]]
    assert starts == ["2026-10-26", "2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30"]
    assert by_date(result["appointments_evolution"]) == {"2026-10-26": 1, "2026-11-02": 3, "2026-11-30": 1}


def test_monthly_bars_cover_every_month_and_the_year_boundary(client, data, session_factory):
    result = dashboard(client, period="last_6_months")
    months = [p["period_start"] for p in result["appointments_by_month"]]
    assert months == ["2026-06-01", "2026-07-01", "2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01"]
    assert by_date(result["appointments_by_month"]) == {"2026-10-01": 1, "2026-11-01": 5}
    assert by_date(result["patients_by_month"]) == {"2026-10-01": 2, "2026-11-01": 2}
    spanning = dashboard(client, period="custom", start_date="2026-11-20", end_date="2027-02-03")
    assert [p["period_start"] for p in spanning["patients_by_month"]] == ["2026-11-01", "2026-12-01", "2027-01-01", "2027-02-01"]
    assert by_date(spanning["patients_by_month"]) == {"2026-11-01": 1, "2026-12-01": 1}  # 30 nov 23:59 y 1 dic 00:00 en Lima


def test_status_distribution_for_the_selected_period_only(client, data):
    slices = {s["status"]: s for s in dashboard(client)["appointments_by_status"]}
    assert {k: v["count"] for k, v in slices.items()} == {"pending": 1, "confirmed": 2, "completed": 1, "cancelled": 1}
    assert {k: v["percentage"] for k, v in slices.items()} == {"pending": 20.0, "confirmed": 40.0, "completed": 20.0, "cancelled": 20.0}
    assert [s["label"] for s in slices.values()] == ["Pendiente", "Confirmada", "Completada", "Cancelada"]
    october = {s["status"]: s["count"] for s in dashboard(client, period="custom", start_date="2026-10-01", end_date="2026-10-31")["appointments_by_status"]}
    assert october == {"pending": 1, "confirmed": 0, "completed": 0, "cancelled": 0}


# --- zona horaria de la clínica ----------------------------------------------------------------


def test_clinic_time_zone_defines_the_day_boundaries(client, data, session_factory):
    day = {"period": "custom", "start_date": "2026-11-01", "end_date": "2026-11-01"}
    assert dashboard(client, **day)["cards"]["total_appointments"] == 1  # Lima: solo 00:30 del 1 nov
    clinic_id = make_clinic(client)
    set_clinic_time_zone(session_factory, clinic_id, "Europe/Madrid")  # UTC+1 en noviembre
    madrid = dashboard(client, **day)
    assert madrid["period"]["time_zone"] == "Europe/Madrid"
    assert madrid["cards"]["total_appointments"] == 2  # 04:30Z y 05:30Z caen el 1 nov en Madrid
    assert by_date(madrid["appointments_evolution"]) == {"2026-11-01": 2}


def test_today_uses_the_clinic_time_zone(client, data, session_factory, monkeypatch):
    monkeypatch.setattr(dashboard_service, "_utc_now", lambda: datetime(2026, 11, 5, 3, 0, tzinfo=timezone.utc))
    lima = dashboard(client)
    assert lima["period"]["today"] == "2026-11-04" and lima["cards"]["appointments_today"] == 2
    set_clinic_time_zone(session_factory, make_clinic(client), "Europe/Madrid")
    madrid = dashboard(client)
    assert madrid["period"]["today"] == "2026-11-05" and madrid["cards"]["appointments_today"] == 1


def test_inactive_clinics_are_ignored_and_the_default_time_zone_is_used(client, session_factory):
    clinic_id = make_clinic(client)
    set_clinic_time_zone(session_factory, clinic_id, "Europe/Madrid")
    client.patch(f"/api/v1/clinics/{clinic_id}/status", json={"is_active": False})
    assert dashboard(client)["period"]["time_zone"] == "America/Lima"


# --- validación --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "params",
    [
        {"period": "custom"},
        {"period": "custom", "start_date": "2026-11-01"},
        {"period": "custom", "start_date": "2026-11-05", "end_date": "2026-11-04"},
        {"period": "current_month", "start_date": "2026-11-01", "end_date": "2026-11-02"},
        {"period": "yesterday"},
        {"group_by": "year"},
        {"period": "custom", "start_date": "no-fecha", "end_date": "2026-11-02"},
        {"period": "custom", "start_date": "2020-01-01", "end_date": "2026-12-31", "group_by": "day"},  # demasiados puntos
    ],
)
def test_invalid_filters_are_rejected(client, params):
    assert_error(client.get(URL, params=params), 422)


# --- seguridad ---------------------------------------------------------------------------------


def test_dashboard_requires_jwt_and_the_dashboard_read_permission(anon_client, session_factory):
    assert_error(anon_client.get(URL), 401)
    without = make_user(session_factory, ["patient.read"])
    assert_error(anon_client.get(URL, headers=bearer(token_for(anon_client, without["email"], without["password"]))), 403)
    allowed = make_user(session_factory, ["dashboard.read"])
    response = anon_client.get(URL, headers=bearer(token_for(anon_client, allowed["email"], allowed["password"])))
    assert ok(response)["cards"]["total_patients"] == 0


def test_openapi_documents_the_dashboard_contract(client):
    spec = client.get("/openapi.json").json()
    operation = spec["paths"]["/api/v1/dashboard"]["get"]
    assert {"HTTPBearer": ["dashboard.read"]} in operation["security"]
    assert {"period", "start_date", "end_date", "group_by"} == {p["name"] for p in operation["parameters"]}
    assert {"200", "401", "403", "422"} <= set(operation["responses"])
    assert date.fromisoformat("2026-11-04")  # el esquema usa fechas ISO
