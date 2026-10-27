from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.clinics.services.clinic_service import (
    ClinicService,
)
from app.shared.database.session import get_db


def get_clinic_service(db: Session = Depends(get_db)) -> ClinicService:
    return ClinicService(db)
