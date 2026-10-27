from typing import Annotated

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, model_validator

SpecialConditionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]


class SpecialConditionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SpecialConditionName
    description: str | None = None


class SpecialConditionUpdateRequest(BaseModel):
    """Actualización parcial: solo se modifican los campos enviados."""

    model_config = ConfigDict(extra="forbid")

    name: SpecialConditionName | None = None
    description: str | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "SpecialConditionUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo: name o description")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name no puede ser nulo")
        return self


class SpecialConditionStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
