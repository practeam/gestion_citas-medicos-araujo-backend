"""Personal que puede recibir citas agendadas por el agente (spec 30 §7.1).

Excepción documentada a «un módulo no importa los modelos de otro» (como `reminders`): una consulta con `JOIN`
sobre roles y especialidades, que el modelo actual no relaciona con los procedimientos.
"""

from sqlalchemy import func, select, union
from sqlalchemy.orm import Session

from app.modules.roles.models.role_model import Role
from app.modules.specialties.models.specialty_model import Specialty
from app.modules.staff_members.models.staff_role_model import StaffRole
from app.modules.staff_members.models.staff_specialty_model import StaffSpecialty


class BookableStaffRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def candidate_ids(self, role_names: list[str], specialty_names: list[str]) -> list[int]:
        """Personal con alguno de los roles o especialidades indicados (sin distinguir mayúsculas)."""
        queries = []
        if role_names:
            queries.append(
                select(StaffRole.staff_member_id)
                .join(Role, Role.id == StaffRole.role_id)
                .where(Role.is_active.is_(True), func.lower(Role.name).in_([name.lower() for name in role_names]))
            )
        if specialty_names:
            queries.append(
                select(StaffSpecialty.staff_member_id)
                .join(Specialty, Specialty.id == StaffSpecialty.specialty_id)
                .where(
                    Specialty.is_active.is_(True),
                    func.lower(Specialty.name).in_([name.lower() for name in specialty_names]),
                )
            )
        if not queries:
            return []
        combined = union(*queries).subquery()
        return sorted(self._session.scalars(select(combined.c[0])).all())
