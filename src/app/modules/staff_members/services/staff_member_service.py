import logging
from datetime import date
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.auth.services.password_service import hash_password
from app.modules.staff_members.models.staff_member_model import StaffMember
from app.modules.staff_members.staff_member_exceptions import (
    StaffMemberCredentialsRequiredError,
    StaffMemberEmailAlreadyExistsError,
    StaffMemberAlreadyExistsError,
    StaffMemberNotAvailableError,
    StaffMemberNotFoundError,
    EmployeeNumberAlreadyExistsError,
    StaffMemberPersonInactiveError,
    StaffMemberPersonNotFoundError,
)
from app.modules.staff_members.repositories.staff_member_repository import StaffMemberRepository
from app.modules.persons.models.person_model import Person
from app.modules.persons.person_exceptions import PersonNotFoundError
from app.modules.persons.services.person_service import PersonService
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class StaffMemberService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = StaffMemberRepository(session)
        self._persons = PersonService(session)

    def create(
        self,
        person_id: int,
        employee_number: str | None,
        hire_date: date | None,
        email: str | None = None,
        password: str | None = None,
    ) -> tuple[StaffMember, Person]:
        """Registra al personal. La API exige `email` y `password`; si se omiten (uso interno, p. ej. el
        bootstrap) la persona debe tener ya ambos, y sus credenciales existentes no se modifican."""
        try:
            person = self._persons.get(person_id)
        except PersonNotFoundError as exc:
            raise StaffMemberPersonNotFoundError() from exc
        if not person.is_active:
            raise StaffMemberPersonInactiveError()
        if self._repository.find_by_person_id(person_id) is not None:
            raise StaffMemberAlreadyExistsError()
        if employee_number is not None and self._repository.find_by_number(employee_number):
            raise EmployeeNumberAlreadyExistsError()
        self._apply_credentials(person, email, password)

        staff_member = StaffMember(
            person_id=person_id, employee_number=employee_number, hire_date=hire_date
        )
        self._save(staff_member)
        logger.info("StaffMember created", extra={"event": "staff_member.created", "staff_member_id": staff_member.id})
        return staff_member, person

    def get(self, staff_member_id: int) -> tuple[StaffMember, Person]:
        found = self._repository.get_with_person(staff_member_id)
        if found is None:
            raise StaffMemberNotFoundError()
        return found

    def ensure_can_receive_work(self, staff_member_id: int) -> tuple[StaffMember, Person]:
        """Política inicial: persona activa, registro activo y `employment_status = active`."""
        staff_member, person = self.get(staff_member_id)
        if not (person.is_active and staff_member.is_active and staff_member.employment_status == "active"):
            raise StaffMemberNotAvailableError()
        return staff_member, person

    def list(
        self,
        name: str | None,
        document_number: str | None,
        employee_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[tuple[StaffMember, Person]], int]:
        return self._repository.list(
            name, document_number, employee_number, is_active, sort_by, order,
            (page - 1) * page_size, page_size,
        )  # fmt: skip

    def update(self, staff_member_id: int, changes: dict[str, Any]) -> tuple[StaffMember, Person]:
        staff_member, person = self.get(staff_member_id)
        if changes.get("employee_number") is not None and self._repository.find_by_number(
            changes["employee_number"], exclude_id=staff_member_id
        ):
            raise EmployeeNumberAlreadyExistsError()
        for field in ("employee_number", "hire_date"):
            if field in changes:
                setattr(staff_member, field, changes[field])
        if changes.get("password") is not None:
            person.password_hash = hash_password(changes["password"])
        self._save(staff_member)
        logger.info("StaffMember updated", extra={"event": "staff_member.updated", "staff_member_id": staff_member.id})
        if changes.get("password") is not None:
            logger.info(
                "StaffMember password changed",
                extra={"event": "staff_member.password_changed", "staff_member_id": staff_member.id},
            )
        return staff_member, person

    def set_status(self, staff_member_id: int, is_active: bool) -> tuple[StaffMember, Person]:
        """Solo cambia el estado del miembro del personal; la persona asociada no se modifica."""
        staff_member, person = self.get(staff_member_id)
        staff_member.is_active = is_active
        self._save(staff_member)
        logger.info(
            "StaffMember status changed",
            extra={"event": "staff_member.status_changed", "staff_member_id": staff_member.id, "is_active": is_active},
        )
        return staff_member, person

    def _apply_credentials(self, person: Person, email: str | None, password: str | None) -> None:
        """Guarda correo y contraseña (hash) en la persona; se confirman junto con el personal en `_save`."""
        email = email or person.email
        if not email or (password is None and not person.password_hash):
            raise StaffMemberCredentialsRequiredError()
        if self._repository.find_staff_by_email(email, exclude_person_id=person.id) is not None:
            raise StaffMemberEmailAlreadyExistsError()
        person.email = email
        if password is not None:
            person.password_hash = hash_password(password)

    def _save(self, staff_member: StaffMember) -> None:
        """Persiste el miembro del personal; las violaciones de unicidad concurrentes se traducen a conflicto."""
        try:
            self._repository.add(staff_member)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            if self._repository.find_by_person_id(staff_member.person_id) is not None:
                raise StaffMemberAlreadyExistsError() from exc
            raise EmployeeNumberAlreadyExistsError() from exc
