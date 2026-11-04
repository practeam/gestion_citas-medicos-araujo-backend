from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import get_settings
from app.modules.auth.auth_exceptions import InvalidTokenError


@dataclass(frozen=True)
class TokenClaims:
    person_id: int
    staff_member_id: int | None


@dataclass(frozen=True)
class IssuedToken:
    access_token: str
    expires_in: int


def issue_access_token(person_id: int, staff_member_id: int) -> IssuedToken:
    """JWT firmado con claims estándar (`sub`, `iat`, `exp`) y el id del trabajador; sin datos sensibles."""
    settings = get_settings()
    issued_at = datetime.now(timezone.utc)
    lifetime = timedelta(minutes=settings.jwt_access_token_expire_minutes)
    payload = {
        "sub": str(person_id),
        "sid": staff_member_id,
        "iat": issued_at,
        "exp": issued_at + lifetime,
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return IssuedToken(access_token=token, expires_in=int(lifetime.total_seconds()))


def decode_access_token(token: str) -> TokenClaims:
    """Valida firma, expiración y algoritmo (fijo por configuración, nunca el del cliente)."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
        return TokenClaims(person_id=int(payload["sub"]), staff_member_id=payload.get("sid"))
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidTokenError() from exc
