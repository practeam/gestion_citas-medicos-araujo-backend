from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.patients.services.patient_service import PatientService
from app.shared.database.session import get_db


def get_patient_service(db: Session = Depends(get_db)) -> PatientService:
    return PatientService(db)
