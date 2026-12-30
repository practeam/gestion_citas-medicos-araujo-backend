from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.shared.schemas.temporal import UTCDatetime

AppointmentStatus = Literal["pending", "confirmed", "completed", "cancelled"]
AppointmentSource = Literal["staff", "whatsapp"]


class AppointmentCreateRequest(BaseModel):
    """El cliente solo envía paciente, personal, intervalo (con zona horaria) y motivo."""

    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(gt=0)
    staff_member_id: int = Field(gt=0)
    starts_at: UTCDatetime
    ends_at: UTCDatetime
    reason: str | None = None

    @model_validator(mode="after")
    def check_interval(self) -> "AppointmentCreateRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at debe ser posterior a starts_at")
        return self


class AppointmentUpdateRequest(BaseModel):
    """Campos editables acordados; el estado se cambia solo con `PATCH .../status`."""

    model_config = ConfigDict(extra="forbid")

    staff_member_id: int | None = Field(default=None, gt=0)
    starts_at: UTCDatetime | None = None
    ends_at: UTCDatetime | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "AppointmentUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo")
        for required in ("staff_member_id", "starts_at", "ends_at"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} no puede ser nulo")
        return self


class AppointmentStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: AppointmentStatus


class AppointmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    staff_member_id: int
    starts_at: datetime
    ends_at: datetime
    status: str
    reason: str | None
    source: AppointmentSource = Field(description="Origen: `whatsapp` si la agendó el paciente por el asistente; `staff` si la registró el personal")
    created_at: datetime
    updated_at: datetime
