from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator


class WeeklyScheduleCreateRequest(BaseModel):
    """Patrón semanal recurrente: `day_of_week` 1=lunes … 7=domingo; no cruza la medianoche."""

    model_config = ConfigDict(extra="forbid")

    day_of_week: int = Field(ge=1, le=7)
    starts_at: time
    ends_at: time
    valid_from: date
    valid_until: date | None = None

    @model_validator(mode="after")
    def check_ranges(self) -> "WeeklyScheduleCreateRequest":
        if self.starts_at >= self.ends_at:
            raise ValueError("starts_at debe ser anterior a ends_at")
        if self.valid_until is not None and self.valid_until < self.valid_from:
            raise ValueError("valid_until no puede ser anterior a valid_from")
        return self


class WeeklyScheduleUpdateRequest(BaseModel):
    """Actualización parcial; la coherencia con los valores actuales se valida en el servicio."""

    model_config = ConfigDict(extra="forbid")

    day_of_week: int | None = Field(default=None, ge=1, le=7)
    starts_at: time | None = None
    ends_at: time | None = None
    valid_from: date | None = None
    valid_until: date | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "WeeklyScheduleUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo")
        for required in ("day_of_week", "starts_at", "ends_at", "valid_from"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} no puede ser nulo")
        return self


class WeeklyScheduleStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class _WeeklyScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    day_of_week: int
    starts_at: time
    ends_at: time
    valid_from: date
    valid_until: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ClinicScheduleResponse(_WeeklyScheduleResponse):
    clinic_id: int


class StaffScheduleResponse(_WeeklyScheduleResponse):
    staff_member_id: int
