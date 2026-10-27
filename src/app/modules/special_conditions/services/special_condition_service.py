import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.special_conditions.models.special_condition_model import SpecialCondition
from app.modules.special_conditions.repositories.special_condition_repository import (
    SpecialConditionRepository,
)
from app.modules.special_conditions.special_condition_exceptions import (
    SpecialConditionNameAlreadyExistsError,
    SpecialConditionNotFoundError,
)
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class SpecialConditionService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = SpecialConditionRepository(session)

    def create(self, name: str, description: str | None) -> SpecialCondition:
        self._ensure_name_available(name)
        special_condition = SpecialCondition(name=name, description=description)
        self._save(special_condition)
        logger.info(
            "Special condition created",
            extra={"event": "special_condition.created", "special_condition_id": special_condition.id},
        )
        return special_condition

    def get(self, special_condition_id: int) -> SpecialCondition:
        special_condition = self._repository.get_by_id(special_condition_id)
        if special_condition is None:
            raise SpecialConditionNotFoundError()
        return special_condition

    def list(
        self,
        name: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[SpecialCondition], int]:
        return self._repository.list(
            name, is_active, sort_by, order, (page - 1) * page_size, page_size
        )

    def update(self, special_condition_id: int, changes: dict[str, str | None]) -> SpecialCondition:
        special_condition = self.get(special_condition_id)
        if "name" in changes and changes["name"] is not None:
            self._ensure_name_available(changes["name"], exclude_id=special_condition_id)
            special_condition.name = changes["name"]
        if "description" in changes:
            special_condition.description = changes["description"]
        self._save(special_condition)
        logger.info(
            "Special condition updated",
            extra={"event": "special_condition.updated", "special_condition_id": special_condition.id},
        )
        return special_condition

    def set_status(self, special_condition_id: int, is_active: bool) -> SpecialCondition:
        special_condition = self.get(special_condition_id)
        special_condition.is_active = is_active
        self._save(special_condition)
        logger.info(
            "Special condition status changed",
            extra={
                "event": "special_condition.status_changed",
                "special_condition_id": special_condition.id,
                "is_active": is_active,
            },
        )
        return special_condition

    def _ensure_name_available(self, name: str, exclude_id: int | None = None) -> None:
        if self._repository.find_by_name(name, exclude_id) is not None:
            raise SpecialConditionNameAlreadyExistsError()

    def _save(self, special_condition: SpecialCondition) -> None:
        """Persiste el registro; una violación de unicidad concurrente se traduce a conflicto."""
        try:
            self._repository.add(special_condition)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise SpecialConditionNameAlreadyExistsError() from exc
