import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.specialties.models.specialty_model import Specialty
from app.modules.specialties.services.specialty_service import SpecialtyService
from app.modules.staff_members.models.staff_specialty_model import StaffSpecialty
from app.modules.staff_members.repositories.staff_specialty_repository import (
    StaffSpecialtyRepository,
)
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.staff_specialty_exceptions import (
    SpecialtyInactiveError,
    StaffSpecialtyNotFoundError,
)

logger = logging.getLogger(__name__)


class StaffSpecialtyService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = StaffSpecialtyRepository(session)
        self._staff = StaffMemberService(session)
        self._specialties = SpecialtyService(session)

    def list(self, staff_member_id: int) -> list[Specialty]:
        self._staff.get(staff_member_id)
        return self._repository.list_specialties(staff_member_id)

    def put(self, staff_member_id: int, specialty_id: int) -> tuple[Specialty, bool]:
        """Asigna la especialidad de forma idempotente. Devuelve (especialidad, creada)."""
        self._staff.get(staff_member_id)
        specialty = self._specialties.get(specialty_id)
        if self._repository.get(staff_member_id, specialty_id) is not None:
            return specialty, False
        if not specialty.is_active:
            raise SpecialtyInactiveError()

        try:
            self._repository.add(
                StaffSpecialty(staff_member_id=staff_member_id, specialty_id=specialty_id)
            )
            self._session.commit()
        except IntegrityError:  # carrera: otra solicitud la creó antes → sigue siendo idempotente
            self._session.rollback()
            return specialty, False
        logger.info(
            "Specialty assigned to staff member",
            extra={
                "event": "staff_specialty.assigned",
                "staff_member_id": staff_member_id,
                "specialty_id": specialty_id,
            },
        )
        return specialty, True

    def remove(self, staff_member_id: int, specialty_id: int) -> Specialty:
        """Quita solo la asociación; el personal y la especialidad se conservan."""
        self._staff.get(staff_member_id)
        specialty = self._specialties.get(specialty_id)
        link = self._repository.get(staff_member_id, specialty_id)
        if link is None:
            raise StaffSpecialtyNotFoundError()
        self._repository.delete(link)
        self._session.commit()
        logger.info(
            "Specialty removed from staff member",
            extra={
                "event": "staff_specialty.removed",
                "staff_member_id": staff_member_id,
                "specialty_id": specialty_id,
            },
        )
        return specialty
