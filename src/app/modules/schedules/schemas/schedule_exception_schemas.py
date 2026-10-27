from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.shared.schemas.temporal import UTCDatetime

# Lista cerrada propuesta por la spec 15 (propia de este dominio, no un catálogo genérico de estados).
ExceptionType = Literal["closure", "absence", "maintenance", "other"]


def _exactly_one_target(clinic_id: int | None, staff_member_id: int | None) -> None:
    if (clinic_id is None) == (staff_member_id is None):
        raise ValueError("Debe indicar exactamente uno de clinic_id o staff_member_id")


class ScheduleExceptionCreateRequest(BaseModel):
    """Bloqueo de la clínica o de un miembro del personal; `starts_at`/`ends_at` exigen zona horaria."""

    model_config = ConfigDict(extra="forbid")

    clinic_id: int | None = Field(default=None, gt=0)
    staff_member_id: int | None = Field(default=None, gt=0)
    exception_type: ExceptionType
    reason: str | None = None
    starts_at: UTCDatetime
    ends_at: UTCDatetime

    @model_validator(mode="after")
    def check(self) -> "ScheduleExceptionCreateRequest":
        _exactly_one_target(self.clinic_id, self.staff_member_id)
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at debe ser posterior a starts_at")
        return self


class ScheduleExceptionUpdateRequest(BaseModel):
    """Actualización parcial; al cambiar objetivo o intervalo se validan de nuevo todas las reglas."""

    model_config = ConfigDict(extra="forbid")

    clinic_id: int | None = Field(default=None, gt=0)
    staff_member_id: int | None = Field(default=None, gt=0)
    exception_type: ExceptionType | None = None
    reason: str | None = None
    starts_at: UTCDatetime | None = None
    ends_at: UTCDatetime | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "ScheduleExceptionUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo")
        for required in ("exception_type", "starts_at", "ends_at"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} no puede ser nulo")
        return self


class ScheduleExceptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    clinic_id: int | None
    staff_member_id: int | None
    exception_type: str
    reason: str | None
    starts_at: datetime
    ends_at: datetime
    created_at: datetime
    updated_at: datetime
