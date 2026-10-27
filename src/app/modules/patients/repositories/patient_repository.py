from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.patients.models.patient_model import Patient
from app.modules.persons.models.person_model import Person
from app.modules.persons.repositories.person_repository import apply_name_search
from app.shared.pagination.page import SortOrder

SORTABLE = {
    "id": Patient.id,
    "created_at": Patient.created_at,
    "patient_number": Patient.patient_number,
    "last_name": Person.last_name,
}


class PatientRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_with_person(self, patient_id: int) -> tuple[Patient, Person] | None:
        statement = (
            select(Patient, Person)
            .join(Person, Person.id == Patient.person_id)
            .where(Patient.id == patient_id)
        )
        row = self._session.execute(statement).first()
        return (row[0], row[1]) if row else None

    def get_by_id(self, patient_id: int) -> Patient | None:
        return self._session.get(Patient, patient_id)

    def find_by_person_id(self, person_id: int) -> Patient | None:
        return self._session.scalars(select(Patient).where(Patient.person_id == person_id)).first()

    def find_by_number(self, patient_number: str, exclude_id: int | None = None) -> Patient | None:
        statement = select(Patient).where(Patient.patient_number == patient_number)
        if exclude_id is not None:
            statement = statement.where(Patient.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, patient: Patient) -> None:
        self._session.add(patient)
        self._session.flush()

    def list(
        self,
        name: str | None,
        document_number: str | None,
        patient_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[tuple[Patient, Person]], int]:
        statement = select(Patient, Person).join(Person, Person.id == Patient.person_id)
        if name:
            statement = apply_name_search(statement, name)
        if document_number is not None:
            statement = statement.where(Person.document_number == document_number)
        if patient_number is not None:
            statement = statement.where(Patient.patient_number == patient_number)
        if is_active is not None:
            statement = statement.where(Patient.is_active == is_active)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self._session.execute(
            statement.order_by(direction, Patient.id).offset(offset).limit(limit)
        ).all()
        return [(row[0], row[1]) for row in rows], total
