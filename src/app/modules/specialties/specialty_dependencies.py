from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.specialties.services.specialty_service import (
    SpecialtyService,
)
from app.shared.database.session import get_db


def get_specialty_service(db: Session = Depends(get_db)) -> SpecialtyService:
    return SpecialtyService(db)
