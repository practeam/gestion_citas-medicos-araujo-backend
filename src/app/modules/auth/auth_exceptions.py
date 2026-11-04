from app.core.exceptions import AppError


class AuthenticationError(AppError):
    """401: no hay una identidad válida. Incluye `WWW-Authenticate` según RFC 6750."""

    status_code = 401
    default_message = "No autenticado"
    headers = {"WWW-Authenticate": "Bearer"}


class InvalidCredentialsError(AuthenticationError):
    """Mensaje único para correo inexistente, contraseña errónea o cuenta sin acceso (evita enumerar usuarios)."""

    default_message = "Credenciales inválidas"


class MissingTokenError(AuthenticationError):
    default_message = "Se requiere un token de acceso"


class InvalidTokenError(AuthenticationError):
    default_message = "El token de acceso no es válido o ha expirado"


class PermissionDeniedError(AppError):
    status_code = 403
    default_message = "No tiene permiso para realizar esta operación"
