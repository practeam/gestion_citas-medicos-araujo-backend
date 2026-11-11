from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.patient_guardians.models.patient_guardian_model import PatientGuardian
from app.modules.patients.models.patient_model import Patient
from app.modules.persons.models.person_model import Person
from app.modules.persons.repositories.person_repository import apply_name_search
from app.shared.pagination.page import SortOrder

GUARDIAN_SORTABLE = {
    "id": PatientGuardian.id,
    "created_at": PatientGuardian.created_at,
    "relationship": PatientGuardian.relationship,
    "last_name": Person.last_name,
}
PATIENT_SORTABLE = {
    "id": PatientGuardian.id,
    "created_at": PatientGuardian.created_at,
    "last_name": Person.last_name,
}


class PatientGuardianRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_for_patient(self, patient_id: int, guardian_id: int) -> tuple[PatientGuardian, Person] | None:
        statement = (
            select(PatientGuardian, Person)
            .join(Person, Person.id == PatientGuardian.person_id)
            .where(PatientGuardian.id == guardian_id, PatientGuardian.patient_id == patient_id)
        )
        row = self._session.execute(statement).first()
        return (row[0], row[1]) if row else None

    def get_by_patient_and_person(self, patient_id: int, person_id: int) -> PatientGuardian | None:
        statement = select(PatientGuardian).where(
            PatientGuardian.patient_id == patient_id, PatientGuardian.person_id == person_id
        )
        return self._session.scalars(statement).first()

    def add(self, link: PatientGuardian) -> None:
        self._session.add(link)
        self._session.flush()

    def delete(self, link: PatientGuardian) -> None:
        self._session.delete(link)
        self._session.flush()

    def list_guardians(
        self,
        patient_id: int,
        name: str | None,
        document_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[tuple[PatientGuardian, Person]], int]:
        """Apoderados de un paciente con sus datos de `person` (un solo JOIN: sin N+1 ni duplicados)."""
        statement = (
            select(PatientGuardian, Person)
            .join(Person, Person.id == PatientGuardian.person_id)
            .where(PatientGuardian.patient_id == patient_id)
        )
        if name:
            statement = apply_name_search(statement, name)
        if document_number is not None:
            statement = statement.where(Person.document_number == document_number)
        if is_active is not None:
            statement = statement.where(Person.is_active == is_active)
        rows, total = self._page(statement, GUARDIAN_SORTABLE[sort_by], order, offset, limit)
        return [(row[0], row[1]) for row in rows], total

    def list_guarded_patients(
        self,
        person_id: int,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[tuple[PatientGuardian, Patient, Person]], int]:
        """Pacientes de los que una persona es apoderada, con la persona de cada paciente."""
        statement = (
            select(PatientGuardian, Patient, Person)
            .join(Patient, Patient.id == PatientGuardian.patient_id)
            .join(Person, Person.id == Patient.person_id)
            .where(PatientGuardian.person_id == person_id)
        )
        if is_active is not None:
            statement = statement.where(Patient.is_active == is_active)
        rows, total = self._page(statement, PATIENT_SORTABLE[sort_by], order, offset, limit)
        return [(row[0], row[1], row[2]) for row in rows], total

    def _page(self, statement, column, order: SortOrder, offset: int, limit: int):
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self._session.execute(
            statement.order_by(direction, PatientGuardian.id).offset(offset).limit(limit)
        ).all()
        return rows, total
