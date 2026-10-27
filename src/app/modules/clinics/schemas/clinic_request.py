from typing import Annotated

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, model_validator

from app.shared.schemas.contact import EmailAddress, PhoneNumber

ClinicName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
ClinicAddress = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]


class ClinicCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ClinicName
    description: str | None = None
    address: ClinicAddress
    phone: PhoneNumber | None = None
    email: EmailAddress | None = None


class ClinicUpdateRequest(BaseModel):
    """Actualización parcial: solo se modifican los campos enviados."""

    model_config = ConfigDict(extra="forbid")

    name: ClinicName | None = None
    description: str | None = None
    address: ClinicAddress | None = None
    phone: PhoneNumber | None = None
    email: EmailAddress | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "ClinicUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo")
        for required in ("name", "address"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} no puede ser nulo")
        return self


class ClinicStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
