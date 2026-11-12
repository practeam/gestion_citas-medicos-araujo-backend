from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.shared.pagination.page import PageResult


class PersonSummary(BaseModel):
    """Datos básicos de identificación, reutilizados por las respuestas de pacientes y personal."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    maternal_last_name: str | None
    document_type: str | None
    document_number: str | None
    is_active: bool


class PersonResponse(PersonSummary):
    birth_date: date | None
    phone: str | None
    phone_whatsapp: str | None
    email: str | None
    address: str | None
    created_at: datetime
    updated_at: datetime


PersonListResult = PageResult[PersonResponse]
