from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.procedures.services.procedure_service import ProcedureService
from app.shared.database.session import get_db


def get_procedure_service(db: Session = Depends(get_db)) -> ProcedureService:
    return ProcedureService(db)
