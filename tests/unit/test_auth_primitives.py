from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import get_settings
from app.modules.auth.auth_exceptions import InvalidTokenError
from app.modules.auth.services.password_service import hash_password, verify_password
from app.modules.auth.services.token_service import decode_access_token, issue_access_token


def _encode(payload: dict, key: str | None = None, algorithm: str | None = None) -> str:
    settings = get_settings()
    return jwt.encode(payload, key or settings.jwt_secret_key, algorithm=algorithm or settings.jwt_algorithm)


def _claims(**overrides) -> dict:
    now = datetime.now(timezone.utc)
    return {"sub": "7", "sid": 3, "iat": now, "exp": now + timedelta(minutes=5), **overrides}


def test_password_is_hashed_with_argon2id_and_verified():
    password_hash = hash_password("admin123")
    assert password_hash.startswith("$argon2id$") and "admin123" not in password_hash
    assert verify_password(password_hash, "admin123")
    assert not verify_password(password_hash, "otra")
    assert not verify_password("no-es-un-hash", "admin123")


def test_issued_token_has_standard_claims_and_no_sensitive_data():
    issued = issue_access_token(person_id=7, staff_member_id=3)
    assert issued.expires_in == get_settings().jwt_access_token_expire_minutes * 60
    payload = jwt.decode(issued.access_token, get_settings().jwt_secret_key, algorithms=["HS256"])
    assert set(payload) == {"sub", "sid", "iat", "exp"} and payload["sub"] == "7"
    claims = decode_access_token(issued.access_token)
    assert (claims.person_id, claims.staff_member_id) == (7, 3)


@pytest.mark.parametrize(
    "token",
    [
        "no-es-un-jwt",
        _encode(_claims(exp=datetime.now(timezone.utc) - timedelta(minutes=1))),  # expirado
        _encode(_claims(), key="otra-clave-distinta-de-mas-de-32-caracteres-xx"),  # firma ajena
        _encode(_claims(), algorithm="HS512"),  # algoritmo distinto al configurado
        _encode({"sub": "7", "iat": datetime.now(timezone.utc)}),  # sin exp
        _encode(_claims(sub="abc")),  # sub no numérico
        jwt.encode(_claims(), key=None, algorithm="none"),  # alg=none
    ],
)
def test_invalid_tokens_are_rejected(token):
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)
