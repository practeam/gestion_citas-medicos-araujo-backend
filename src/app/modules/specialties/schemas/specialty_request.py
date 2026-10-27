from typing import Annotated

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, model_validator

SpecialtyName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]


class SpecialtyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SpecialtyName
    description: str | None = None


class SpecialtyUpdateRequest(BaseModel):
    """Actualización parcial: solo se modifican los campos enviados."""

    model_config = ConfigDict(extra="forbid")

    name: SpecialtyName | None = None
    description: str | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "SpecialtyUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo: name o description")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name no puede ser nulo")
        return self


class SpecialtyStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
