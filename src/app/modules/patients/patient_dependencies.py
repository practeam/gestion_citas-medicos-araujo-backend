from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.patients.services.patient_service import PatientService
from app.modules.patients.services.patient_special_condition_service import (
    PatientSpecialConditionService,
)
from app.shared.database.session import get_db


def get_patient_service(db: Session = Depends(get_db)) -> PatientService:
    return PatientService(db)


def get_patient_special_condition_service(db: Session = Depends(get_db)) -> PatientSpecialConditionService:
    return PatientSpecialConditionService(db)
