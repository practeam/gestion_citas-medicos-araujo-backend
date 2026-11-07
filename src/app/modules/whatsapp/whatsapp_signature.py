"""Validación de la firma de los webhooks de Meta (`X-Hub-Signature-256`)."""

import hashlib
import hmac

SIGNATURE_HEADER = "X-Hub-Signature-256"
_PREFIX = "sha256="


def compute_signature(app_secret: str, body: bytes) -> str:
    return _PREFIX + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()


def is_valid_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """HMAC-SHA256 del cuerpo **crudo** con el App Secret, comparado en tiempo constante."""
    if not app_secret or not header or not header.startswith(_PREFIX):
        return False
    return hmac.compare_digest(compute_signature(app_secret, body), header)
