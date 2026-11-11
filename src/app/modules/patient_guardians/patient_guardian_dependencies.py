from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.patient_guardians.services.patient_guardian_service import PatientGuardianService
from app.shared.database.session import get_db


def get_patient_guardian_service(db: Session = Depends(get_db)) -> PatientGuardianService:
    return PatientGuardianService(db)
