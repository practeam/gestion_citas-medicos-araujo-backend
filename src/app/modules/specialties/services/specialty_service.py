import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.specialties.models.specialty_model import Specialty
from app.modules.specialties.repositories.specialty_repository import (
    SpecialtyRepository,
)
from app.modules.specialties.specialty_exceptions import (
    SpecialtyNameAlreadyExistsError,
    SpecialtyNotFoundError,
)
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class SpecialtyService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = SpecialtyRepository(session)

    def create(self, name: str, description: str | None) -> Specialty:
        self._ensure_name_available(name)
        specialty = Specialty(name=name, description=description)
        self._save(specialty)
        logger.info(
            "Specialty created",
            extra={"event": "specialty.created", "specialty_id": specialty.id},
        )
        return specialty

    def get(self, specialty_id: int) -> Specialty:
        specialty = self._repository.get_by_id(specialty_id)
        if specialty is None:
            raise SpecialtyNotFoundError()
        return specialty

    def list(
        self,
        name: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Specialty], int]:
        return self._repository.list(
            name, is_active, sort_by, order, (page - 1) * page_size, page_size
        )

    def update(self, specialty_id: int, changes: dict[str, str | None]) -> Specialty:
        specialty = self.get(specialty_id)
        if "name" in changes and changes["name"] is not None:
            self._ensure_name_available(changes["name"], exclude_id=specialty_id)
            specialty.name = changes["name"]
        if "description" in changes:
            specialty.description = changes["description"]
        self._save(specialty)
        logger.info(
            "Specialty updated",
            extra={"event": "specialty.updated", "specialty_id": specialty.id},
        )
        return specialty

    def set_status(self, specialty_id: int, is_active: bool) -> Specialty:
        specialty = self.get(specialty_id)
        specialty.is_active = is_active
        self._save(specialty)
        logger.info(
            "Specialty status changed",
            extra={
                "event": "specialty.status_changed",
                "specialty_id": specialty.id,
                "is_active": is_active,
            },
        )
        return specialty

    def _ensure_name_available(self, name: str, exclude_id: int | None = None) -> None:
        if self._repository.find_by_name(name, exclude_id) is not None:
            raise SpecialtyNameAlreadyExistsError()

    def _save(self, specialty: Specialty) -> None:
        """Persiste el registro; una violación de unicidad concurrente se traduce a conflicto."""
        try:
            self._repository.add(specialty)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise SpecialtyNameAlreadyExistsError() from exc
