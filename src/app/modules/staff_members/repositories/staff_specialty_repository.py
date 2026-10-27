from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.specialties.models.specialty_model import Specialty
from app.modules.staff_members.models.staff_specialty_model import StaffSpecialty


class StaffSpecialtyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, staff_member_id: int, specialty_id: int) -> StaffSpecialty | None:
        return self._session.get(StaffSpecialty, (staff_member_id, specialty_id))

    def add(self, link: StaffSpecialty) -> None:
        self._session.add(link)
        self._session.flush()

    def delete(self, link: StaffSpecialty) -> None:
        self._session.delete(link)
        self._session.flush()

    def list_specialties(self, staff_member_id: int) -> list[Specialty]:
        statement = (
            select(Specialty)
            .join(StaffSpecialty, StaffSpecialty.specialty_id == Specialty.id)
            .where(StaffSpecialty.staff_member_id == staff_member_id)
            .order_by(Specialty.id)
        )
        return list(self._session.scalars(statement).all())
