from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Argon2id con los parámetros por defecto recomendados de argon2-cffi.
_hasher = PasswordHasher()

# Hash de relleno: se verifica cuando el correo no existe para que el tiempo de respuesta
# no delate si la cuenta existe (evita enumerar usuarios).
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing-equalization")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def waste_verification_time(password: str) -> None:
    verify_password(_DUMMY_HASH, password)
