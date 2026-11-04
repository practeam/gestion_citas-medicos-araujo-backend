from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.permissions.models.permission_model import Permission
from app.modules.persons.models.person_model import Person
from app.modules.roles.models.role_model import Role
from app.modules.roles.models.role_permission_model import RolePermission
from app.modules.staff_members.models.staff_member_model import StaffMember
from app.modules.staff_members.models.staff_role_model import StaffRole


class AuthRepository:
    """Consultas de la cadena `person → staff_member → staff_role → role → role_permission → permission`."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # --- identidad ----------------------------------------------------------------------------

    def find_login_candidate(self, email: str) -> tuple[Person, StaffMember] | None:
        statement = (
            select(Person, StaffMember)
            .join(StaffMember, StaffMember.person_id == Person.id)
            .where(func.lower(Person.email) == email.lower(), Person.password_hash.is_not(None))
            .order_by(Person.id)
        )
        row = self._session.execute(statement).first()
        return (row[0], row[1]) if row else None

    def get_identity(self, person_id: int) -> tuple[Person, StaffMember] | None:
        statement = (
            select(Person, StaffMember)
            .join(StaffMember, StaffMember.person_id == Person.id)
            .where(Person.id == person_id)
        )
        row = self._session.execute(statement).first()
        return (row[0], row[1]) if row else None

    # --- roles y permisos efectivos -----------------------------------------------------------

    def list_active_role_names(self, staff_member_id: int) -> list[str]:
        statement = (
            select(Role.name)
            .join(StaffRole, StaffRole.role_id == Role.id)
            .where(StaffRole.staff_member_id == staff_member_id, Role.is_active.is_(True))
            .order_by(Role.name)
        )
        return list(self._session.scalars(statement).all())

    def list_effective_permission_names(self, staff_member_id: int) -> list[str]:
        """Permisos activos de los roles activos del trabajador, sin duplicados."""
        statement = (
            select(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(Role, Role.id == RolePermission.role_id)
            .join(StaffRole, StaffRole.role_id == Role.id)
            .where(
                StaffRole.staff_member_id == staff_member_id,
                Role.is_active.is_(True),
                Permission.is_active.is_(True),
            )
            .distinct()
            .order_by(Permission.name)
        )
        return list(self._session.scalars(statement).all())

    # --- bootstrap ----------------------------------------------------------------------------

    def find_role_by_name(self, name: str) -> Role | None:
        return self._session.scalars(select(Role).where(func.lower(Role.name) == name.lower())).first()

    def find_permission_by_name(self, name: str) -> Permission | None:
        return self._session.scalars(select(Permission).where(Permission.name == name)).first()

    def list_active_permission_ids(self) -> list[int]:
        return list(self._session.scalars(select(Permission.id).where(Permission.is_active.is_(True))).all())

    def list_role_permission_ids(self, role_id: int) -> set[int]:
        statement = select(RolePermission.permission_id).where(RolePermission.role_id == role_id)
        return set(self._session.scalars(statement).all())

    def find_person_by_email(self, email: str) -> Person | None:
        statement = select(Person).where(func.lower(Person.email) == email.lower()).order_by(Person.id)
        return self._session.scalars(statement).first()

    def find_staff_by_person_id(self, person_id: int) -> StaffMember | None:
        return self._session.scalars(select(StaffMember).where(StaffMember.person_id == person_id)).first()

    def has_role(self, staff_member_id: int, role_id: int) -> bool:
        statement = select(StaffRole).where(
            StaffRole.staff_member_id == staff_member_id, StaffRole.role_id == role_id
        )
        return self._session.scalars(statement).first() is not None

    def set_password_hash(self, person: Person, password_hash: str) -> None:
        person.password_hash = password_hash
        self._session.add(person)
        self._session.flush()
