from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.patients.models.patient_special_condition_model import PatientSpecialCondition
from app.modules.special_conditions.models.special_condition_model import SpecialCondition


class PatientSpecialConditionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, patient_id: int, special_condition_id: int) -> PatientSpecialCondition | None:
        return self._session.get(PatientSpecialCondition, (patient_id, special_condition_id))

    def add(self, link: PatientSpecialCondition) -> None:
        self._session.add(link)
        self._session.flush()

    def delete(self, link: PatientSpecialCondition) -> None:
        self._session.delete(link)
        self._session.flush()

    def list_for_patient(
        self, patient_id: int
    ) -> list[tuple[PatientSpecialCondition, SpecialCondition]]:
        statement = (
            select(PatientSpecialCondition, SpecialCondition)
            .join(
                SpecialCondition,
                SpecialCondition.id == PatientSpecialCondition.special_condition_id,
            )
            .where(PatientSpecialCondition.patient_id == patient_id)
            .order_by(SpecialCondition.id)
        )
        return [(row[0], row[1]) for row in self._session.execute(statement).all()]
