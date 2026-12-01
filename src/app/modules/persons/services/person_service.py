import logging
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.persons.models.person_model import Person
from app.modules.persons.person_exceptions import (
    PersonDocumentAlreadyExistsError,
    PersonDocumentIncompleteError,
    PersonNotFoundError,
)
from app.modules.persons.repositories.person_repository import PersonRepository
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)

EDITABLE_FIELDS = (
    "first_name",
    "last_name",
    "maternal_last_name",
    "document_type",
    "document_number",
    "birth_date",
    "phone",
    "phone_whatsapp",
    "email",
    "address",
)


class PersonService:
    """Servicio público del módulo; también lo usan `patients` y `staff_members`."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = PersonRepository(session)

    def create(self, data: dict[str, Any]) -> Person:
        if data.get("document_type") is not None:
            self._ensure_document_available(data["document_type"], data["document_number"])
        person = Person(**data)
        self._save(person)
        logger.info("Person created", extra={"event": "person.created", "person_id": person.id})
        return person

    def get(self, person_id: int) -> Person:
        person = self._repository.get_by_id(person_id)
        if person is None:
            raise PersonNotFoundError()
        return person

    def find_by_document(self, document_type: str, document_number: str) -> Person | None:
        return self._repository.find_by_document(document_type, document_number)

    def find_by_phone(self, phones: list[str]) -> Person | None:
        """Búsqueda exacta (p. ej. el de un contacto de mensajería); prioriza `phone_whatsapp` sobre `phone`."""
        return self._repository.find_by_phone(phones)

    def list(
        self,
        name: str | None,
        document_type: str | None,
        document_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Person], int]:
        return self._repository.list(
            name, document_type, document_number, is_active, sort_by, order,
            (page - 1) * page_size, page_size,
        )  # fmt: skip

    def update(self, person_id: int, changes: dict[str, Any]) -> Person:
        person = self.get(person_id)

        document_type = changes.get("document_type", person.document_type)
        document_number = changes.get("document_number", person.document_number)
        if (document_type is None) != (document_number is None):
            raise PersonDocumentIncompleteError()
        if document_type is not None and (
            document_type != person.document_type or document_number != person.document_number
        ):
            self._ensure_document_available(document_type, document_number, exclude_id=person_id)

        for field in EDITABLE_FIELDS:
            if field in changes:
                setattr(person, field, changes[field])
        self._save(person)
        logger.info("Person updated", extra={"event": "person.updated", "person_id": person.id})
        return person

    def set_status(self, person_id: int, is_active: bool) -> Person:
        person = self.get(person_id)
        person.is_active = is_active
        self._save(person)
        logger.info(
            "Person status changed",
            extra={"event": "person.status_changed", "person_id": person.id, "is_active": is_active},
        )
        return person

    def _ensure_document_available(
        self, document_type: str, document_number: str, exclude_id: int | None = None
    ) -> None:
        if self._repository.find_by_document(document_type, document_number, exclude_id):
            raise PersonDocumentAlreadyExistsError()

    def _save(self, person: Person) -> None:
        """Persiste la persona; una violación de unicidad concurrente se traduce a conflicto."""
        try:
            self._repository.add(person)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise PersonDocumentAlreadyExistsError() from exc
