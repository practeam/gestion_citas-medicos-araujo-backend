from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

PatientNumber = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        min_length=1,
        max_length=30,
        pattern=r"^[A-Za-z0-9._/-]+$",
    ),
]
# Observaciones administrativas; no sustituyen una historia clínica.
PatientNotes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class PatientCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(gt=0)
    patient_number: PatientNumber | None = None
    notes: PatientNotes | None = None


class PatientUpdateRequest(BaseModel):
    """Actualización parcial de los datos específicos del paciente (no de la persona)."""

    model_config = ConfigDict(extra="forbid")

    patient_number: PatientNumber | None = None
    notes: PatientNotes | None = None

    @model_validator(mode="after")
    def check_fields(self) -> "PatientUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo: patient_number o notes")
        return self


class PatientStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool
