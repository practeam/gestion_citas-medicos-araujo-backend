from datetime import date, datetime

from pydantic import BaseModel

from app.modules.staff_members.models.staff_member_model import StaffMember
from app.modules.persons.models.person_model import Person
from app.modules.persons.schemas.person_response import PersonSummary
from app.shared.pagination.page import PageResult


class StaffMemberResponse(BaseModel):
    id: int
    person_id: int
    employee_number: str | None
    hire_date: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    person: PersonSummary

    @classmethod
    def build(cls, staff_member: StaffMember, person: Person) -> "StaffMemberResponse":
        """Combina el personal con el resumen de su persona (sin duplicar datos personales)."""
        return cls(
            id=staff_member.id,
            person_id=staff_member.person_id,
            employee_number=staff_member.employee_number,
            hire_date=staff_member.hire_date,
            is_active=staff_member.is_active,
            created_at=staff_member.created_at,
            updated_at=staff_member.updated_at,
            person=PersonSummary.model_validate(person),
        )


StaffMemberListResult = PageResult[StaffMemberResponse]
