from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.shared.pagination.page import PageResult


class ClinicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    address: str
    phone: str | None
    email: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


ClinicListResult = PageResult[ClinicResponse]
