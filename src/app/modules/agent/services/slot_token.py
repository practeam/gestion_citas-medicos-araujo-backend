"""`slot_id` firmado (spec 30 §7.2): el modelo no inventa horarios ni personal.

Token autocontenido y sin estado: lleva conversación, paciente, profesional, horario, procedimientos y
vencimiento, firmado con HMAC. `book_appointment` solo acepta tokens emitidos por el sistema para esa conversación.
"""

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timezone

SIGNATURE_BYTES = 12


class SlotTokenError(Exception):
    """El token no es válido (firma, formato, conversación o paciente)."""


class SlotTokenExpiredError(SlotTokenError):
    """El token venció."""


@dataclass(frozen=True)
class SlotPayload:
    conversation_id: int
    patient_id: int  # 0 si se emitió antes de identificar al paciente
    staff_member_id: int
    starts_at: datetime
    ends_at: datetime
    procedure_ids: tuple[int, ...]
    expires_at: datetime


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _key(secret: str) -> bytes:
    return hashlib.sha256(b"agent-slot:" + secret.encode()).digest()


def _sign(secret: str, body: str) -> str:
    return _b64(hmac.new(_key(secret), body.encode(), hashlib.sha256).digest()[:SIGNATURE_BYTES])


def encode_slot(secret: str, payload: SlotPayload) -> str:
    data = [
        payload.conversation_id,
        payload.patient_id,
        payload.staff_member_id,
        int(payload.starts_at.timestamp()),
        int(payload.ends_at.timestamp()),
        list(payload.procedure_ids),
        int(payload.expires_at.timestamp()),
    ]
    body = _b64(json.dumps(data, separators=(",", ":")).encode())
    return f"{body}.{_sign(secret, body)}"


def decode_slot(secret: str, token: str, conversation_id: int, now: datetime | None = None) -> SlotPayload:
    try:
        body, signature = token.strip().split(".")
        if not hmac.compare_digest(signature, _sign(secret, body)):
            raise SlotTokenError()
        conv, patient, staff, start, end, procedures, expires = json.loads(_unb64(body))
        payload = SlotPayload(
            conversation_id=int(conv),
            patient_id=int(patient),
            staff_member_id=int(staff),
            starts_at=datetime.fromtimestamp(int(start), tz=timezone.utc),
            ends_at=datetime.fromtimestamp(int(end), tz=timezone.utc),
            procedure_ids=tuple(int(p) for p in procedures),
            expires_at=datetime.fromtimestamp(int(expires), tz=timezone.utc),
        )
    except SlotTokenError:
        raise
    except Exception as exc:  # noqa: BLE001 - cualquier formato inesperado es un token inválido
        raise SlotTokenError() from exc
    if payload.conversation_id != conversation_id:
        raise SlotTokenError()
    if payload.expires_at <= (now or datetime.now(timezone.utc)):
        raise SlotTokenExpiredError()
    return payload
