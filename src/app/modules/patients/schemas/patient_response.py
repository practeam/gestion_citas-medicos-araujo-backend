from datetime import datetime

from pydantic import BaseModel

from app.modules.patients.models.patient_model import Patient
from app.modules.persons.models.person_model import Person
from app.modules.persons.schemas.person_response import PersonSummary
from app.shared.pagination.page import PageResult


class PatientResponse(BaseModel):
    id: int
    person_id: int
    patient_number: str | None
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    person: PersonSummary

    @classmethod
    def build(cls, patient: Patient, person: Person) -> "PatientResponse":
        """Combina el paciente con el resumen de su persona (sin duplicar datos personales)."""
        return cls(
            id=patient.id,
            person_id=patient.person_id,
            patient_number=patient.patient_number,
            notes=patient.notes,
            is_active=patient.is_active,
            created_at=patient.created_at,
            updated_at=patient.updated_at,
            person=PersonSummary.model_validate(person),
        )


PatientListResult = PageResult[PatientResponse]
