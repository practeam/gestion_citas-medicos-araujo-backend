from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    model_validator,
)

ProcedureName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
]
ProcedureCode = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=50)
]
# Importes con `Decimal` (nunca `float`), no negativos y con a lo sumo dos decimales.
BasePrice = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
# Entero estricto (rechaza 30.5) acotado al rango de INTEGER de PostgreSQL.
DurationMinutes = Annotated[StrictInt, Field(gt=0, le=2_147_483_647)]
ParentProcedureId = Annotated[StrictInt, Field(gt=0, le=2_147_483_647)]

REQUIRED_FIELDS = ("name", "base_price", "base_duration_minutes")


class ProcedureCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_procedure_id: ParentProcedureId | None = None
    code: ProcedureCode | None = None
    name: ProcedureName
    base_price: BasePrice
    base_duration_minutes: DurationMinutes
    description: str | None = None


class ProcedureUpdateRequest(BaseModel):
    """Actualización parcial: solo se modifican los campos enviados."""

    model_config = ConfigDict(extra="forbid")

    parent_procedure_id: ParentProcedureId | None = None
    code: ProcedureCode | None = None
    name: ProcedureName | None = None
    base_price: BasePrice | None = None
    base_duration_minutes: DurationMinutes | None = None
    description: str | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "ProcedureUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo")
        for required in REQUIRED_FIELDS:
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} no puede ser nulo")
        return self


class ProcedureStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
