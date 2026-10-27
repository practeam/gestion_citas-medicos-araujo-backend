from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.modules.special_conditions.schemas.special_condition_response import (
    SpecialConditionResponse,
)

# Observaciones de la relación; no son un diagnóstico ni sustituyen la historia clínica.
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class PatientSpecialConditionPutRequest(BaseModel):
    """`PUT` reemplaza la relación: `{}` equivale a asignarla sin notas (`notes: null`)."""

    model_config = ConfigDict(extra="forbid")

    notes: Notes | None = None


class PatientSpecialConditionNotesRequest(BaseModel):
    """`PATCH` modifica únicamente `notes` (obligatorio en el cuerpo; `null` las borra)."""

    model_config = ConfigDict(extra="forbid")

    notes: Notes | None


class PatientSpecialConditionResponse(BaseModel):
    patient_id: int
    special_condition: SpecialConditionResponse
    notes: str | None
