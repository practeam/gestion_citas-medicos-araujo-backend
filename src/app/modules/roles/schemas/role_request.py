from typing import Annotated

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, model_validator

# `name` se normaliza (espacios externos eliminados) antes de validar longitud y unicidad.
RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class RoleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: RoleName
    description: str | None = None


class RoleUpdateRequest(BaseModel):
    """Actualización parcial: solo se modifican los campos enviados."""

    model_config = ConfigDict(extra="forbid")

    name: RoleName | None = None
    description: str | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "RoleUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo: name o description")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name no puede ser nulo")
        return self


class RoleStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
