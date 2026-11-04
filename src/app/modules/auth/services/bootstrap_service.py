import logging

from sqlalchemy.orm import Session

from app.modules.auth.auth_permission_catalog import (
    ADMIN_ROLE_DESCRIPTION,
    ADMIN_ROLE_NAME,
    PERMISSION_CATALOG,
)
from app.modules.auth.repositories.auth_repository import AuthRepository
from app.modules.auth.services.password_service import hash_password
from app.modules.permissions.models.permission_model import Permission
from app.modules.permissions.services.permission_service import PermissionService
from app.modules.persons.services.person_service import PersonService
from app.modules.roles.models.role_model import Role
from app.modules.roles.services.role_permission_service import RolePermissionService
from app.modules.roles.services.role_service import RoleService
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.services.staff_role_service import StaffRoleService

logger = logging.getLogger(__name__)


class SecurityBootstrapService:
    """Datos iniciales de seguridad. Idempotente: se puede ejecutar tantas veces como se quiera.

    El administrador no recibe excepciones en la autorización: su acceso completo sale de tener
    el rol `admin` asociado a todos los permisos activos mediante `role_permission`.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = AuthRepository(session)
        self._roles = RoleService(session)
        self._permissions = PermissionService(session)
        self._role_permissions = RolePermissionService(session)
        self._persons = PersonService(session)
        self._staff = StaffMemberService(session)
        self._staff_roles = StaffRoleService(session)

    def run(self, admin_email: str, admin_password: str) -> None:
        role = self.ensure_admin_role()
        self.sync_permissions()
        self.link_permissions_to_admin(role)
        self.ensure_admin_user(role, admin_email, admin_password)

    def ensure_admin_role(self) -> Role:
        role = self._repository.find_role_by_name(ADMIN_ROLE_NAME)
        if role is None:
            role = self._roles.create(ADMIN_ROLE_NAME, ADMIN_ROLE_DESCRIPTION)
        elif not role.is_active:
            logger.warning("Admin role is inactive", extra={"event": "auth.bootstrap_admin_role_inactive"})
        return role

    def sync_permissions(self) -> None:
        """Crea los permisos faltantes y actualiza descripciones; no elimina ni reactiva permisos."""
        for name, description in PERMISSION_CATALOG.items():
            permission = self._repository.find_permission_by_name(name)
            if permission is None:
                self._permissions.create(name, description)
            elif permission.description != description:
                self._permissions.update_description(permission.id, description)

    def link_permissions_to_admin(self, role: Role) -> None:
        """Asocia al rol `admin` todos los permisos activos que aún no tiene (otros roles no se tocan)."""
        if not role.is_active:
            return
        linked = self._repository.list_role_permission_ids(role.id)
        for permission_id in self._repository.list_active_permission_ids():
            if permission_id not in linked:
                self._role_permissions.assign(role.id, permission_id)

    def ensure_admin_user(self, role: Role, email: str, password: str) -> None:
        person = self._repository.find_person_by_email(email)
        if person is None:
            person = self._persons.create(
                {
                    "first_name": "Administrador",
                    "last_name": "Sistema",
                    "email": email,
                    "password_hash": hash_password(password),
                }
            )
        elif person.password_hash is None:  # nunca se sobrescribe una contraseña existente
            self._repository.set_password_hash(person, hash_password(password))
            self._session.commit()

        staff_member = self._repository.find_staff_by_person_id(person.id)
        if staff_member is None:
            staff_member, _ = self._staff.create(person.id, None, None)
        if role.is_active and not self._repository.has_role(staff_member.id, role.id):
            self._staff_roles.assign(staff_member.id, role.id)
        logger.info(
            "Security bootstrap completed",
            extra={"event": "auth.bootstrap_completed", "person_id": person.id, "staff_member_id": staff_member.id},
        )
