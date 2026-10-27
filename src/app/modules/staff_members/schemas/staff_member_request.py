from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

EmployeeNumber = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        min_length=1,
        max_length=30,
        pattern=r"^[A-Za-z0-9._/-]+$",
    ),
]


class StaffMemberCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(gt=0)
    employee_number: EmployeeNumber | None = None
    hire_date: date | None = None


class StaffMemberUpdateRequest(BaseModel):
    """Actualización parcial de los datos específicos del personal (no de la persona)."""

    model_config = ConfigDict(extra="forbid")

    employee_number: EmployeeNumber | None = None
    hire_date: date | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "StaffMemberUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo: employee_number o hire_date")
        return self


class StaffMemberStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
