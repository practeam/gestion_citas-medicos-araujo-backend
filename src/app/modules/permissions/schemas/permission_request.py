from typing import Annotated

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints

# Convención `<recurso>.<accion>` en minúsculas, p. ej. `appointment.cancel` (spec 02).
PermissionName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=120,
        pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$",
    ),
]


class PermissionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: PermissionName
    description: str | None = None


class PermissionUpdateRequest(BaseModel):
    """Solo se puede modificar la descripción: `name` es inmutable y se rechaza por `extra="forbid"`."""

    model_config = ConfigDict(extra="forbid")

    description: str | None


class PermissionStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
