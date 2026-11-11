import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.patient_guardians.models.patient_guardian_model import PatientGuardian
from app.modules.patient_guardians.patient_guardian_constants import GuardianRelationship
from app.modules.patient_guardians.patient_guardian_exceptions import (
    GuardianAlreadyAssignedError,
    GuardianPatientInactiveError,
    GuardianPersonInactiveError,
    GuardianPersonNotFoundError,
    PatientGuardianNotFoundError,
)
from app.modules.patient_guardians.repositories.patient_guardian_repository import PatientGuardianRepository
from app.modules.patients.models.patient_model import Patient
from app.modules.patients.services.patient_service import PatientService
from app.modules.persons.models.person_model import Person
from app.modules.persons.person_exceptions import PersonNotFoundError
from app.modules.persons.services.person_service import PersonService
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class PatientGuardianService:
    """Asocia personas existentes como apoderados de pacientes. No crea personas ni pacientes.

    Reutiliza `PatientService` y `PersonService` (existencia y estado); los datos personales siguen
    viviendo solo en `person`. Los registros de log llevan identificadores, nunca nombres ni documentos.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = PatientGuardianRepository(session)
        self._patients = PatientService(session)
        self._persons = PersonService(session)

    # --- apoderados de un paciente ----------------------------------------------------------

    def create(
        self, patient_id: int, person_id: int, relationship: GuardianRelationship
    ) -> tuple[PatientGuardian, Person]:
        patient, _ = self._patients.get(patient_id)  # 404 si el paciente no existe
        if not patient.is_active:
            raise GuardianPatientInactiveError()
        try:
            person = self._persons.get(person_id)
        except PersonNotFoundError as exc:
            raise GuardianPersonNotFoundError() from exc
        if not person.is_active:
            raise GuardianPersonInactiveError()
        if self._repository.get_by_patient_and_person(patient_id, person_id) is not None:
            raise GuardianAlreadyAssignedError()

        link = PatientGuardian(patient_id=patient_id, person_id=person_id, relationship=relationship)
        try:
            self._repository.add(link)
            self._session.commit()
        except IntegrityError as exc:  # asociación concurrente: `UNIQUE (patient_id, person_id)` es la garantía final
            self._session.rollback()
            raise GuardianAlreadyAssignedError() from exc
        logger.info(
            "Guardian assigned to patient",
            extra={
                "event": "patient_guardian.created",
                "patient_id": patient_id,
                "person_id": person_id,
                "guardian_id": link.id,
            },
        )
        return link, person

    def get(self, patient_id: int, guardian_id: int) -> tuple[PatientGuardian, Person]:
        self._patients.get(patient_id)
        found = self._repository.get_for_patient(patient_id, guardian_id)
        if found is None:
            raise PatientGuardianNotFoundError()
        return found

    def list_for_patient(
        self,
        patient_id: int,
        name: str | None,
        document_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[tuple[PatientGuardian, Person]], int]:
        self._patients.get(patient_id)
        return self._repository.list_guardians(
            patient_id, name, document_number, is_active, sort_by, order, (page - 1) * page_size, page_size
        )

    def update_relationship(
        self, patient_id: int, guardian_id: int, relationship: GuardianRelationship
    ) -> tuple[PatientGuardian, Person]:
        link, person = self.get(patient_id, guardian_id)
        link.relationship = relationship
        self._repository.add(link)
        self._session.commit()
        logger.info(
            "Guardian relationship updated",
            extra={"event": "patient_guardian.updated", "patient_id": patient_id, "guardian_id": guardian_id},
        )
        return link, person

    def remove(self, patient_id: int, guardian_id: int) -> tuple[PatientGuardian, Person]:
        """Elimina solo la asociación; el paciente, la persona y las demás asociaciones se conservan."""
        link, person = self.get(patient_id, guardian_id)
        self._repository.delete(link)
        self._session.commit()
        logger.info(
            "Guardian removed from patient",
            extra={"event": "patient_guardian.removed", "patient_id": patient_id, "guardian_id": guardian_id},
        )
        return link, person

    # --- pacientes de un apoderado ----------------------------------------------------------

    def list_guarded_patients(
        self,
        person_id: int,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[tuple[PatientGuardian, Patient, Person]], int]:
        self._persons.get(person_id)  # 404 si la persona no existe
        return self._repository.list_guarded_patients(
            person_id, is_active, sort_by, order, (page - 1) * page_size, page_size
        )
