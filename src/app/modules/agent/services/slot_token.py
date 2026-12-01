"""Tokens firmados del agente: `slot_id` (horario) y `appointment_ref` (cita). Specs 30 §7.2 y 31 §6.3.

El modelo no inventa horarios ni IDs de citas: solo copia tokens que emitió el sistema. Son autocontenidos y
sin estado: llevan conversación, paciente, datos del horario o de la cita y vencimiento, firmados con HMAC. El tipo
(`s` horario, `r` cita) forma parte de la firma, de modo que un token de un tipo nunca sirve como el otro.
"""

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timezone

SIGNATURE_BYTES = 12
KIND_SLOT = "s"
KIND_REF = "r"


class SlotTokenError(Exception):
    """El token no es válido (firma, formato, tipo, conversación o paciente)."""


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
    appointment_id: int = 0  # != 0: horario para reprogramar esa cita (spec 31); solo sirve en reschedule


@dataclass(frozen=True)
class AppointmentRefPayload:
    conversation_id: int
    patient_id: int
    appointment_id: int
    starts_at: datetime  # horario de la cita al listarla (para detectar cambios posteriores)
    expires_at: datetime


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _key(secret: str) -> bytes:
    return hashlib.sha256(b"agent-slot:" + secret.encode()).digest()


def _sign(secret: str, kind: str, body: str) -> str:
    return _b64(hmac.new(_key(secret), f"{kind}.{body}".encode(), hashlib.sha256).digest()[:SIGNATURE_BYTES])


def _encode(secret: str, kind: str, data: list) -> str:
    body = _b64(json.dumps(data, separators=(",", ":")).encode())
    return f"{body}.{_sign(secret, kind, body)}"


def _decode(secret: str, kind: str, token: str) -> list:
    try:
        body, signature = token.strip().split(".")
        if not hmac.compare_digest(signature, _sign(secret, kind, body)):
            raise SlotTokenError()
        data = json.loads(_unb64(body))
    except SlotTokenError:
        raise
    except Exception as exc:  # noqa: BLE001 - cualquier formato inesperado es un token inválido
        raise SlotTokenError() from exc
    if not isinstance(data, list):
        raise SlotTokenError()
    return data


def _ts(value: datetime) -> int:
    return int(value.timestamp())


def _from_ts(value) -> datetime:
    return datetime.fromtimestamp(int(value), tz=timezone.utc)


# --- horarios ---------------------------------------------------------------------------------------


def encode_slot(secret: str, payload: SlotPayload) -> str:
    return _encode(
        secret,
        KIND_SLOT,
        [
            payload.conversation_id, payload.patient_id, payload.staff_member_id,
            _ts(payload.starts_at), _ts(payload.ends_at), list(payload.procedure_ids),
            _ts(payload.expires_at), payload.appointment_id,
        ],
    )  # fmt: skip


def decode_slot(secret: str, token: str, conversation_id: int, now: datetime | None = None) -> SlotPayload:
    data = _decode(secret, KIND_SLOT, token)
    try:
        conv, patient, staff, start, end, procedures, expires, appointment = data
        payload = SlotPayload(
            int(conv), int(patient), int(staff), _from_ts(start), _from_ts(end),
            tuple(int(p) for p in procedures), _from_ts(expires), int(appointment),
        )  # fmt: skip
    except Exception as exc:  # noqa: BLE001
        raise SlotTokenError() from exc
    _check(payload.conversation_id, payload.expires_at, conversation_id, now)
    return payload


# --- citas ------------------------------------------------------------------------------------------


def encode_ref(secret: str, payload: AppointmentRefPayload) -> str:
    return _encode(
        secret,
        KIND_REF,
        [payload.conversation_id, payload.patient_id, payload.appointment_id, _ts(payload.starts_at), _ts(payload.expires_at)],
    )


def decode_ref(secret: str, token: str, conversation_id: int, now: datetime | None = None) -> AppointmentRefPayload:
    data = _decode(secret, KIND_REF, token)
    try:
        conv, patient, appointment, start, expires = data
        payload = AppointmentRefPayload(int(conv), int(patient), int(appointment), _from_ts(start), _from_ts(expires))
    except Exception as exc:  # noqa: BLE001
        raise SlotTokenError() from exc
    _check(payload.conversation_id, payload.expires_at, conversation_id, now)
    return payload


def _check(token_conversation: int, expires_at: datetime, conversation_id: int, now: datetime | None) -> None:
    if token_conversation != conversation_id:
        raise SlotTokenError()
    if expires_at <= (now or datetime.now(timezone.utc)):
        raise SlotTokenExpiredError()
