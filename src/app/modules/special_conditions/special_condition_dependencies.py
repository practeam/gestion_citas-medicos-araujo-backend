from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.special_conditions.services.special_condition_service import (
    SpecialConditionService,
)
from app.shared.database.session import get_db


def get_special_condition_service(db: Session = Depends(get_db)) -> SpecialConditionService:
    return SpecialConditionService(db)
