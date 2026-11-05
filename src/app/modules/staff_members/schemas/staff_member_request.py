from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from app.shared.schemas.contact import EmailAddress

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


# Sin `strip`: los espacios forman parte de la contraseña. Nunca se devuelve ni se registra.
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class StaffMemberCreateRequest(BaseModel):
    """El personal inicia sesión con correo y contraseña, por lo que ambos son obligatorios al crearlo."""

    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(gt=0)
    email: EmailAddress = Field(description="Correo de inicio de sesión; se guarda en la persona")
    password: Password = Field(description="Contraseña inicial (8 a 128 caracteres)")
    employee_number: EmployeeNumber | None = None
    hire_date: date | None = None


class StaffMemberUpdateRequest(BaseModel):
    """Actualización parcial de los datos del personal; `password` es opcional."""

    model_config = ConfigDict(extra="forbid")

    employee_number: EmployeeNumber | None = None
    hire_date: date | None = None
    password: Password | None = Field(default=None, description="Nueva contraseña (opcional)")

    @model_validator(mode="after")
    def check_fields(self) -> "StaffMemberUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo: employee_number, hire_date o password")
        if "password" in self.model_fields_set and self.password is None:
            raise ValueError("password no puede ser null")
        return self


class StaffMemberStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
