import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.clinics.clinic_exceptions import ClinicNameAlreadyExistsError, ClinicNotFoundError
from app.modules.clinics.models.clinic_model import Clinic
from app.modules.clinics.repositories.clinic_repository import ClinicRepository
from app.shared.pagination.page import SortOrder

logger = logging.getLogger(__name__)

EDITABLE_FIELDS = ("name", "description", "address", "phone", "email")


class ClinicService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = ClinicRepository(session)

    def create(
        self,
        name: str,
        description: str | None,
        address: str,
        phone: str | None,
        email: str | None,
    ) -> Clinic:
        self._ensure_name_available(name)
        clinic = Clinic(
            name=name, description=description, address=address, phone=phone, email=email
        )
        self._save(clinic)
        logger.info("Clinic created", extra={"event": "clinic.created", "clinic_id": clinic.id})
        return clinic

    def get(self, clinic_id: int) -> Clinic:
        clinic = self._repository.get_by_id(clinic_id)
        if clinic is None:
            raise ClinicNotFoundError()
        return clinic

    def list(
        self,
        name: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        page: int,
        page_size: int,
    ) -> tuple[list[Clinic], int]:
        return self._repository.list(
            name, is_active, sort_by, order, (page - 1) * page_size, page_size
        )

    def update(self, clinic_id: int, changes: dict[str, str | None]) -> Clinic:
        clinic = self.get(clinic_id)
        if "name" in changes and changes["name"] is not None:
            self._ensure_name_available(changes["name"], exclude_id=clinic_id)
        for field in EDITABLE_FIELDS:
            if field in changes:
                setattr(clinic, field, changes[field])
        self._save(clinic)
        logger.info("Clinic updated", extra={"event": "clinic.updated", "clinic_id": clinic.id})
        return clinic

    def set_status(self, clinic_id: int, is_active: bool) -> Clinic:
        clinic = self.get(clinic_id)
        clinic.is_active = is_active
        self._save(clinic)
        logger.info(
            "Clinic status changed",
            extra={"event": "clinic.status_changed", "clinic_id": clinic.id, "is_active": is_active},
        )
        return clinic

    def _ensure_name_available(self, name: str, exclude_id: int | None = None) -> None:
        if self._repository.find_by_name(name, exclude_id) is not None:
            raise ClinicNameAlreadyExistsError()

    def _save(self, clinic: Clinic) -> None:
        """Persiste el registro; una violación de unicidad concurrente se traduce a conflicto."""
        try:
            self._repository.add(clinic)
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ClinicNameAlreadyExistsError() from exc
