import logging
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.patients.models.patient_model import Patient
from app.modules.patients.patient_exceptions import (
    PatientAlreadyExistsError,
    PatientNotFoundError,
    PatientNumberAlreadyExistsError,
    PatientPersonInactiveError,
    PatientPersonNotFoundError,
)
from app.modules.patients.repositories.patient_repository import PatientRepository
from app.modules.persons.models.person_model import Person
from app.modules.persons.person_exceptions import PersonNotFoundError
from app.modules.persons.services.person_service import PersonService
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class PatientService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = PatientRepository(session)
        self._persons = PersonService(session)

    def create(
        self, person_id: int, patient_number: str | None, notes: str | None
    ) -> tuple[Patient, Person]:
        try:
            person = self._persons.get(person_id)
        except PersonNotFoundError as exc:
            raise PatientPersonNotFoundError() from exc
        if not person.is_active:
            raise PatientPersonInactiveError()
        if self._repository.find_by_person_id(person_id) is not None:
            raise PatientAlreadyExistsError()
        if patient_number is not None and self._repository.find_by_number(patient_number):
            raise PatientNumberAlreadyExistsError()

        patient = Patient(person_id=person_id, patient_number=patient_number, notes=notes)
        self._save(patient)
        logger.info("Patient created", extra={"event": "patient.created", "patient_id": patient.id})
        return patient, person

    def find_by_person_id(self, person_id: int) -> Patient | None:
        return self._repository.find_by_person_id(person_id)

    def get(self, patient_id: int) -> tuple[Patient, Person]:
        found = self._repository.get_with_person(patient_id)
        if found is None:
            raise PatientNotFoundError()
        return found

    def list(
        self,
        name: str | None,
        document_number: str | None,
        patient_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[tuple[Patient, Person]], int]:
        return self._repository.list(
            name, document_number, patient_number, is_active, sort_by, order,
            (page - 1) * page_size, page_size,
        )  # fmt: skip

    def update(self, patient_id: int, changes: dict[str, Any]) -> tuple[Patient, Person]:
        patient, person = self.get(patient_id)
        if changes.get("patient_number") is not None and self._repository.find_by_number(
            changes["patient_number"], exclude_id=patient_id
        ):
            raise PatientNumberAlreadyExistsError()
        for field in ("patient_number", "notes"):
            if field in changes:
                setattr(patient, field, changes[field])
        self._save(patient)
        logger.info("Patient updated", extra={"event": "patient.updated", "patient_id": patient.id})
        return patient, person

    def set_status(self, patient_id: int, is_active: bool) -> tuple[Patient, Person]:
        """Solo cambia el estado del paciente; la persona asociada no se modifica."""
        patient, person = self.get(patient_id)
        patient.is_active = is_active
        self._save(patient)
        logger.info(
            "Patient status changed",
            extra={"event": "patient.status_changed", "patient_id": patient.id, "is_active": is_active},
        )
        return patient, person

    def _save(self, patient: Patient) -> None:
        """Persiste el paciente; las violaciones de unicidad concurrentes se traducen a conflicto."""
        try:
            self._repository.add(patient)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            if self._repository.find_by_person_id(patient.person_id) is not None:
                raise PatientAlreadyExistsError() from exc
            raise PatientNumberAlreadyExistsError() from exc
