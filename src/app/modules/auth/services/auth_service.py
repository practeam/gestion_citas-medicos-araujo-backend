import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.modules.auth.auth_exceptions import InvalidCredentialsError, InvalidTokenError
from app.modules.auth.repositories.auth_repository import AuthRepository
from app.modules.auth.services.password_service import verify_password, waste_verification_time
from app.modules.auth.services.token_service import IssuedToken, decode_access_token, issue_access_token
from app.modules.persons.models.person_model import Person
from app.modules.staff_members.models.staff_member_model import StaffMember

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Identidad y autorizaciones efectivas de una solicitud, calculadas desde la base de datos."""

    person_id: int
    staff_member_id: int
    first_name: str
    last_name: str
    maternal_last_name: str | None
    email: str | None
    roles: tuple[str, ...]
    permissions: frozenset[str]

    def has_permission(self, name: str) -> bool:
        return name in self.permissions


class AuthService:
    """Único punto de autenticación y de cálculo de permisos efectivos (RBAC)."""

    def __init__(self, session: Session) -> None:
        self._repository = AuthRepository(session)

    def login(self, email: str, password: str) -> tuple[IssuedToken, AuthenticatedUser]:
        candidate = self._repository.find_login_candidate(email)
        if candidate is None:
            waste_verification_time(password)
            self._login_failed("unknown_email")
        person, staff_member = candidate
        if not verify_password(person.password_hash or "", password):
            self._login_failed("wrong_password", person.id)
        reason = self._access_denied_reason(person, staff_member)
        if reason is not None:
            self._login_failed(reason, person.id)

        user = self._build_user(person, staff_member)
        token = issue_access_token(person.id, staff_member.id)
        logger.info(
            "Login succeeded",
            extra={"event": "auth.login_succeeded", "person_id": person.id, "staff_member_id": staff_member.id},
        )
        return token, user

    def authenticate(self, token: str) -> AuthenticatedUser:
        """Valida el JWT y recalcula persona, trabajador, roles y permisos en cada solicitud."""
        claims = decode_access_token(token)
        identity = self._repository.get_identity(claims.person_id)
        if identity is None or self._access_denied_reason(*identity) is not None:
            logger.warning(
                "Token rejected",
                extra={"event": "auth.token_rejected", "person_id": claims.person_id},
            )
            raise InvalidTokenError()
        return self._build_user(*identity)

    # --- internos ------------------------------------------------------------------------------

    def _build_user(self, person: Person, staff_member: StaffMember) -> AuthenticatedUser:
        return AuthenticatedUser(
            person_id=person.id,
            staff_member_id=staff_member.id,
            first_name=person.first_name,
            last_name=person.last_name,
            maternal_last_name=person.maternal_last_name,
            email=person.email,
            roles=tuple(self._repository.list_active_role_names(staff_member.id)),
            permissions=frozenset(self._repository.list_effective_permission_names(staff_member.id)),
        )

    @staticmethod
    def _access_denied_reason(person: Person, staff_member: StaffMember) -> str | None:
        if not person.is_active:
            return "person_inactive"
        if not staff_member.is_active:
            return "staff_member_inactive"
        if staff_member.employment_status != "active":
            return "employment_not_active"
        return None

    @staticmethod
    def _login_failed(reason: str, person_id: int | None = None) -> None:
        """El motivo real solo se registra; al cliente siempre se le devuelve el mismo mensaje."""
        logger.warning(
            "Login failed",
            extra={"event": "auth.login_failed", "reason": reason, "person_id": person_id},
        )
        raise InvalidCredentialsError()
