from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.patient_guardians.models.patient_guardian_model import PatientGuardian
from app.modules.patient_guardians.patient_guardian_constants import GuardianRelationship
from app.modules.patients.models.patient_model import Patient
from app.modules.persons.models.person_model import Person
from app.modules.persons.schemas.person_response import PersonSummary
from app.shared.pagination.page import PageResult


class GuardianCreateRequest(BaseModel):
    """El paciente va en la ruta; la persona debe existir (no se crea ninguna persona aquí)."""

    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(gt=0, description="Persona existente y activa que actuará como apoderado")
    relationship: GuardianRelationship = Field(description="Parentesco con el paciente")


class GuardianUpdateRequest(BaseModel):
    """Solo el parentesco es editable; `id`, `patient_id`, `person_id` y las fechas se rechazan."""

    model_config = ConfigDict(extra="forbid")

    relationship: GuardianRelationship


class PatientSummary(BaseModel):
    """Datos mínimos del paciente (sin `notes`, que pueden contener información sensible)."""

    id: int
    person_id: int
    patient_number: str | None
    is_active: bool
    person: PersonSummary


class GuardianResponse(BaseModel):
    """Un apoderado de un paciente: los datos personales vienen de `person` y no se duplican."""

    id: int = Field(description="Identificador de la asociación (`guardian_id` en las rutas)")
    patient_id: int
    person_id: int
    relationship: GuardianRelationship
    created_at: datetime
    updated_at: datetime
    person: PersonSummary

    @classmethod
    def build(cls, link: PatientGuardian, person: Person) -> "GuardianResponse":
        return cls(
            id=link.id,
            patient_id=link.patient_id,
            person_id=link.person_id,
            relationship=link.relationship,
            created_at=link.created_at,
            updated_at=link.updated_at,
            person=PersonSummary.model_validate(person),
        )


class GuardedPatientResponse(BaseModel):
    """Un paciente del que una persona es apoderada, con el parentesco de esa relación."""

    id: int = Field(description="Identificador de la asociación")
    patient_id: int
    person_id: int = Field(description="Persona apoderada")
    relationship: GuardianRelationship
    created_at: datetime
    updated_at: datetime
    patient: PatientSummary

    @classmethod
    def build(cls, link: PatientGuardian, patient: Patient, patient_person: Person) -> "GuardedPatientResponse":
        return cls(
            id=link.id,
            patient_id=link.patient_id,
            person_id=link.person_id,
            relationship=link.relationship,
            created_at=link.created_at,
            updated_at=link.updated_at,
            patient=PatientSummary(
                id=patient.id,
                person_id=patient.person_id,
                patient_number=patient.patient_number,
                is_active=patient.is_active,
                person=PersonSummary.model_validate(patient_person),
            ),
        )


GuardianListResult = PageResult[GuardianResponse]
GuardedPatientListResult = PageResult[GuardedPatientResponse]
