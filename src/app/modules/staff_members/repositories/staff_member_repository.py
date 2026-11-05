from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.staff_members.models.staff_member_model import StaffMember
from app.modules.persons.models.person_model import Person
from app.modules.persons.repositories.person_repository import apply_name_search
from app.shared.pagination.page import SortOrder

SORTABLE = {
    "id": StaffMember.id,
    "created_at": StaffMember.created_at,
    "employee_number": StaffMember.employee_number,
    "last_name": Person.last_name,
}


class StaffMemberRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_with_person(self, staff_member_id: int) -> tuple[StaffMember, Person] | None:
        statement = (
            select(StaffMember, Person)
            .join(Person, Person.id == StaffMember.person_id)
            .where(StaffMember.id == staff_member_id)
        )
        row = self._session.execute(statement).first()
        return (row[0], row[1]) if row else None

    def get_by_id(self, staff_member_id: int) -> StaffMember | None:
        return self._session.get(StaffMember, staff_member_id)

    def find_by_person_id(self, person_id: int) -> StaffMember | None:
        return self._session.scalars(select(StaffMember).where(StaffMember.person_id == person_id)).first()

    def find_by_number(self, employee_number: str, exclude_id: int | None = None) -> StaffMember | None:
        statement = select(StaffMember).where(StaffMember.employee_number == employee_number)
        if exclude_id is not None:
            statement = statement.where(StaffMember.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, staff_member: StaffMember) -> None:
        self._session.add(staff_member)
        self._session.flush()

    def list(
        self,
        name: str | None,
        document_number: str | None,
        employee_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[tuple[StaffMember, Person]], int]:
        statement = select(StaffMember, Person).join(Person, Person.id == StaffMember.person_id)
        if name:
            statement = apply_name_search(statement, name)
        if document_number is not None:
            statement = statement.where(Person.document_number == document_number)
        if employee_number is not None:
            statement = statement.where(StaffMember.employee_number == employee_number)
        if is_active is not None:
            statement = statement.where(StaffMember.is_active == is_active)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = self._session.execute(
            statement.order_by(direction, StaffMember.id).offset(offset).limit(limit)
        ).all()
        return [(row[0], row[1]) for row in rows], total

    def find_staff_by_email(self, email: str, exclude_person_id: int | None = None) -> StaffMember | None:
        """Miembro del personal cuya persona usa ese correo (sin distinguir mayúsculas); es el identificador de login."""
        statement = (
            select(StaffMember)
            .join(Person, Person.id == StaffMember.person_id)
            .where(func.lower(Person.email) == email.lower())
        )
        if exclude_person_id is not None:
            statement = statement.where(Person.id != exclude_person_id)
        return self._session.scalars(statement).first()
