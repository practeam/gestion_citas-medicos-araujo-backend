from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.modules.schedules.schemas.schedule_exception_schemas import _exactly_one_target
from app.shared.schemas.temporal import UTCDatetime


class ScheduleOverrideCreateRequest(BaseModel):
    """Intervalo puntual extraordinario; no representa ausencias ni cierres (eso es una excepción)."""

    model_config = ConfigDict(extra="forbid")

    clinic_id: int | None = Field(default=None, gt=0)
    staff_member_id: int | None = Field(default=None, gt=0)
    starts_at: UTCDatetime
    ends_at: UTCDatetime
    reason: str | None = None
    is_active: StrictBool = True

    @model_validator(mode="after")
    def check(self) -> "ScheduleOverrideCreateRequest":
        _exactly_one_target(self.clinic_id, self.staff_member_id)
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at debe ser posterior a starts_at")
        return self


class ScheduleOverrideUpdateRequest(BaseModel):
    """El objetivo (clínica o personal) no se puede cambiar: se crea otro override."""

    model_config = ConfigDict(extra="forbid")

    starts_at: UTCDatetime | None = None
    ends_at: UTCDatetime | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "ScheduleOverrideUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo")
        for required in ("starts_at", "ends_at"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} no puede ser nulo")
        return self


class ScheduleOverrideStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class ScheduleOverrideResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    clinic_id: int | None
    staff_member_id: int | None
    starts_at: datetime
    ends_at: datetime
    reason: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
