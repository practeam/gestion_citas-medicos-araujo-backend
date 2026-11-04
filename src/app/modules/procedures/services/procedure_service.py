import logging
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.procedures.models.procedure_model import Procedure
from app.modules.procedures.procedure_exceptions import (
    InvalidPriceRangeError,
    ParentProcedureInactiveError,
    ParentProcedureNotFoundError,
    ProcedureCircularHierarchyError,
    ProcedureCodeAlreadyExistsError,
    ProcedureNameAlreadyExistsError,
    ProcedureNotFoundError,
    ProcedureSelfParentError,
)
from app.modules.procedures.repositories.procedure_repository import ProcedureRepository
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)


class ProcedureService:
    """Administra el catálogo de procedimientos; también lo consulta `appointments`."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = ProcedureRepository(session)

    def create(
        self,
        name: str,
        base_price: Decimal,
        base_duration_minutes: int,
        code: str | None = None,
        parent_procedure_id: int | None = None,
        description: str | None = None,
    ) -> Procedure:
        self._ensure_name_available(name)
        if code is not None:
            self._ensure_code_available(code)
        if parent_procedure_id is not None:
            self._validate_parent(parent_procedure_id)
        procedure = Procedure(
            parent_procedure_id=parent_procedure_id,
            code=code,
            name=name,
            base_price=base_price,
            base_duration_minutes=base_duration_minutes,
            description=description,
            is_active=True,
        )
        self._save(procedure)
        logger.info(
            "Procedure created",
            extra={"event": "procedure.created", "procedure_id": procedure.id},
        )
        return procedure

    def get(self, procedure_id: int) -> Procedure:
        procedure = self._repository.get_by_id(procedure_id)
        if procedure is None:
            raise ProcedureNotFoundError()
        return procedure

    def list(
        self,
        search: str | None,
        is_active: bool | None,
        parent_procedure_id: int | None,
        min_price: Decimal | None,
        max_price: Decimal | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Procedure], int]:
        if min_price is not None and max_price is not None and min_price > max_price:
            raise InvalidPriceRangeError()
        return self._repository.list(
            search,
            is_active,
            parent_procedure_id,
            min_price,
            max_price,
            sort_by,
            order,
            (page - 1) * page_size,
            page_size,
        )

    def update(self, procedure_id: int, changes: dict[str, Any]) -> Procedure:
        procedure = self.get(procedure_id)
        if "name" in changes:
            self._ensure_name_available(changes["name"], exclude_id=procedure_id)
        if changes.get("code") is not None:
            self._ensure_code_available(changes["code"], exclude_id=procedure_id)
        new_parent = changes.get("parent_procedure_id")
        if new_parent is not None and new_parent != procedure.parent_procedure_id:
            self._validate_parent(new_parent, child_id=procedure_id)
        # Los campos no enviados conservan su valor actual.
        for field, value in changes.items():
            setattr(procedure, field, value)
        self._save(procedure)
        logger.info(
            "Procedure updated",
            extra={"event": "procedure.updated", "procedure_id": procedure.id},
        )
        return procedure

    def set_status(self, procedure_id: int, is_active: bool) -> Procedure:
        procedure = self.get(procedure_id)
        procedure.is_active = is_active
        self._save(procedure)
        logger.info(
            "Procedure status changed",
            extra={
                "event": "procedure.status_changed",
                "procedure_id": procedure.id,
                "is_active": is_active,
            },
        )
        return procedure

    def _ensure_name_available(self, name: str, exclude_id: int | None = None) -> None:
        if self._repository.find_by_name(name, exclude_id) is not None:
            raise ProcedureNameAlreadyExistsError()

    def _ensure_code_available(self, code: str, exclude_id: int | None = None) -> None:
        if self._repository.find_by_code(code, exclude_id) is not None:
            raise ProcedureCodeAlreadyExistsError()

    def _validate_parent(self, parent_id: int, child_id: int | None = None) -> None:
        """El padre debe existir, estar activo y no formar un ciclo con `child_id`."""
        if parent_id == child_id:
            raise ProcedureSelfParentError()
        parent = self._repository.get_by_id(parent_id)
        if parent is None:
            raise ParentProcedureNotFoundError()
        if child_id is not None:
            self._ensure_no_cycle(parent, child_id)
        if not parent.is_active:
            raise ParentProcedureInactiveError()

    def _ensure_no_cycle(self, new_parent: Procedure, child_id: int) -> None:
        """Recorre los ancestros del nuevo padre: si aparece `child_id` habría un ciclo."""
        visited: set[int] = set()
        ancestor: Procedure | None = new_parent
        while ancestor is not None and ancestor.id not in visited:
            if ancestor.id == child_id:
                raise ProcedureCircularHierarchyError()
            visited.add(ancestor.id)
            parent_id = ancestor.parent_procedure_id
            ancestor = None if parent_id is None else self._repository.get_by_id(parent_id)

    def _save(self, procedure: Procedure) -> None:
        """Persiste el registro; una violación de unicidad concurrente del código es un conflicto."""
        try:
            self._repository.add(procedure)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            if procedure.code is None:
                raise
            raise ProcedureCodeAlreadyExistsError() from exc
