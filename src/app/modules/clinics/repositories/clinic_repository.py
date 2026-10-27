from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.clinics.models.clinic_model import Clinic
from app.shared.pagination.page import SortOrder

SORTABLE = {
    "id": Clinic.id,
    "name": Clinic.name,
    "created_at": Clinic.created_at,
}


class ClinicRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, clinic_id: int) -> Clinic | None:
        return self._session.get(Clinic, clinic_id)

    def find_by_name(self, name: str, exclude_id: int | None = None) -> Clinic | None:
        """Busca por nombre sin distinguir mayúsculas de minúsculas."""
        statement = select(Clinic).where(
            func.lower(Clinic.name) == name.lower()
        )
        if exclude_id is not None:
            statement = statement.where(Clinic.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, clinic: Clinic) -> None:
        self._session.add(clinic)
        self._session.flush()

    def list(
        self,
        name: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[Clinic], int]:
        statement = select(Clinic)
        if name is not None:
            statement = statement.where(
                func.lower(Clinic.name).contains(name.lower(), autoescape=True)
            )
        if is_active is not None:
            statement = statement.where(Clinic.is_active == is_active)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(direction, Clinic.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
