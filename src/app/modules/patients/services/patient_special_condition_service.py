import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.patients.models.patient_special_condition_model import PatientSpecialCondition
from app.modules.patients.patient_special_condition_exceptions import (
    PatientSpecialConditionNotFoundError,
    SpecialConditionInactiveError,
)
from app.modules.patients.repositories.patient_special_condition_repository import (
    PatientSpecialConditionRepository,
)
from app.modules.patients.services.patient_service import PatientService
from app.modules.special_conditions.models.special_condition_model import SpecialCondition
from app.modules.special_conditions.services.special_condition_service import (
    SpecialConditionService,
)

logger = logging.getLogger(__name__)


class PatientSpecialConditionService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = PatientSpecialConditionRepository(session)
        self._patients = PatientService(session)
        self._conditions = SpecialConditionService(session)

    def list(self, patient_id: int) -> list[tuple[PatientSpecialCondition, SpecialCondition]]:
        self._patients.get(patient_id)
        return self._repository.list_for_patient(patient_id)

    def put(
        self, patient_id: int, special_condition_id: int, notes: str | None
    ) -> tuple[PatientSpecialCondition, SpecialCondition, bool]:
        """Asigna o reemplaza las notas de forma idempotente. Devuelve (relación, condición, creada)."""
        self._patients.get(patient_id)
        condition = self._conditions.get(special_condition_id)
        link = self._repository.get(patient_id, special_condition_id)

        created = link is None
        if created:
            if not condition.is_active:
                raise SpecialConditionInactiveError()
            link = PatientSpecialCondition(
                patient_id=patient_id, special_condition_id=special_condition_id, notes=notes
            )
        else:
            link.notes = notes  # una relación ya existente puede seguir editándose

        try:
            self._repository.add(link)
            self._session.commit()
        except IntegrityError:  # carrera con otra asignación idéntica: se reemplazan las notas
            self._session.rollback()
            link = self._repository.get(patient_id, special_condition_id)
            if link is None:
                raise
            link.notes = notes
            self._session.commit()
            created = False
        logger.info(
            "Special condition set for patient",
            extra={
                "event": "patient_special_condition.set",
                "patient_id": patient_id,
                "special_condition_id": special_condition_id,
            },
        )
        return link, condition, created

    def update_notes(
        self, patient_id: int, special_condition_id: int, notes: str | None
    ) -> tuple[PatientSpecialCondition, SpecialCondition]:
        self._patients.get(patient_id)
        condition = self._conditions.get(special_condition_id)
        link = self._repository.get(patient_id, special_condition_id)
        if link is None:
            raise PatientSpecialConditionNotFoundError()
        link.notes = notes
        self._repository.add(link)
        self._session.commit()
        return link, condition

    def remove(
        self, patient_id: int, special_condition_id: int
    ) -> tuple[PatientSpecialCondition, SpecialCondition]:
        """Quita solo la relación; la condición del catálogo y el paciente se conservan."""
        self._patients.get(patient_id)
        condition = self._conditions.get(special_condition_id)
        link = self._repository.get(patient_id, special_condition_id)
        if link is None:
            raise PatientSpecialConditionNotFoundError()
        self._repository.delete(link)
        self._session.commit()
        logger.info(
            "Special condition removed from patient",
            extra={
                "event": "patient_special_condition.removed",
                "patient_id": patient_id,
                "special_condition_id": special_condition_id,
            },
        )
        return link, condition
