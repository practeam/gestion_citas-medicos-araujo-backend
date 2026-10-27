from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

# Importes con `Decimal` (nunca `float`), no negativos y con a lo sumo dos decimales.
Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]


class AppointmentDetailCreateRequest(BaseModel):
    """`duration_minutes` no se acepta: lo calcula el backend (`base_duration_minutes * quantity`).

    `unit_price` es opcional; si se envía debe coincidir con el precio base del procedimiento
    (los precios negociados no están permitidos en esta fase).
    """

    model_config = ConfigDict(extra="forbid")

    procedure_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=1000)
    unit_price: Money | None = None
    notes: str | None = None


class AppointmentDetailUpdateRequest(BaseModel):
    """Solo cantidad y notas; precio, duración, cita y procedimiento no se modifican."""

    model_config = ConfigDict(extra="forbid")

    quantity: int | None = Field(default=None, ge=1, le=1000)
    notes: str | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "AppointmentDetailUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo: quantity o notes")
        if "quantity" in self.model_fields_set and self.quantity is None:
            raise ValueError("quantity no puede ser nulo")
        return self


class AppointmentDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    appointment_id: int
    procedure_id: int
    quantity: int
    unit_price: Decimal
    duration_minutes: int
    notes: str | None

    @computed_field  # importe de línea derivado; no se persiste
    @property
    def line_amount(self) -> Decimal:
        return (self.unit_price * self.quantity).quantize(Decimal("0.01"))
