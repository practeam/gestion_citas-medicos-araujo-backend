import re
from datetime import date
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    StrictBool,
    StringConstraints,
    model_validator,
)

from app.shared.schemas.contact import EmailAddress, PhoneNumber

PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PersonAddress = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]

# Normalización documental: el tipo en mayúsculas y el número sin espacios y en mayúsculas.
DocumentType = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, min_length=1, max_length=30, pattern=r"^[A-Za-z0-9_]+$"
    ),
]
DocumentNumber = Annotated[
    str,
    BeforeValidator(lambda value: re.sub(r"\s+", "", value) if isinstance(value, str) else value),
    StringConstraints(to_upper=True, min_length=1, max_length=30, pattern=r"^[A-Za-z0-9./-]+$"),
]


def _not_in_future(value: date) -> date:
    if value > date.today():
        raise ValueError("La fecha de nacimiento no puede estar en el futuro")
    return value


BirthDate = Annotated[date, AfterValidator(_not_in_future)]


class PersonCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: PersonName
    last_name: PersonName
    maternal_last_name: PersonName | None = None
    document_type: DocumentType | None = None
    document_number: DocumentNumber | None = None
    birth_date: BirthDate | None = None
    phone: PhoneNumber | None = None
    phone_whatsapp: PhoneNumber | None = None
    email: EmailAddress | None = None
    address: PersonAddress | None = None

    @model_validator(mode="after")
    def check_document(self) -> "PersonCreateRequest":
        if (self.document_type is None) != (self.document_number is None):
            raise ValueError("document_type y document_number deben indicarse juntos")
        return self


class PersonUpdateRequest(BaseModel):
    """Actualización parcial. La coherencia del documento se valida en el servicio con el estado actual."""

    model_config = ConfigDict(extra="forbid")

    first_name: PersonName | None = None
    last_name: PersonName | None = None
    maternal_last_name: PersonName | None = None
    document_type: DocumentType | None = None
    document_number: DocumentNumber | None = None
    birth_date: BirthDate | None = None
    phone: PhoneNumber | None = None
    phone_whatsapp: PhoneNumber | None = None
    email: EmailAddress | None = None
    address: PersonAddress | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "PersonUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo")
        for required in ("first_name", "last_name"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} no puede ser nulo")
        return self


class PersonStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
