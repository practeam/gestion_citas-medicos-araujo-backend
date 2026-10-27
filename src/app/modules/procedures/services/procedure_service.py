from sqlalchemy.orm import Session

from app.modules.procedures.models.procedure_model import Procedure
from app.modules.procedures.procedure_exceptions import ProcedureNotFoundError


class ProcedureService:
    """Acceso de lectura al catálogo; la administración del catálogo aún no tiene spec."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, procedure_id: int) -> Procedure:
        procedure = self._session.get(Procedure, procedure_id)
        if procedure is None:
            raise ProcedureNotFoundError()
        return procedure
