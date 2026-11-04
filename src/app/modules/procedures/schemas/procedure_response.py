from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.shared.pagination.page import PageResult


class ProcedureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_procedure_id: int | None
    code: str | None
    name: str
    base_price: Decimal
    base_duration_minutes: int
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


ProcedureListResult = PageResult[ProcedureResponse]
