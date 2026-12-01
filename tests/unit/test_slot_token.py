"""`slot_id` firmado (spec 30 §7.2): el modelo no puede inventar ni alterar horarios."""

from datetime import datetime, timedelta, timezone

import pytest

from app.modules.agent.services.slot_token import (
    SlotPayload,
    SlotTokenError,
    SlotTokenExpiredError,
    decode_slot,
    encode_slot,
)

SECRET = "clave-de-pruebas-" * 3
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def payload(**overrides) -> SlotPayload:
    values = {
        "conversation_id": 7, "patient_id": 3, "staff_member_id": 2,
        "starts_at": NOW + timedelta(days=2), "ends_at": NOW + timedelta(days=2, minutes=30),
        "procedure_ids": (4, 5), "expires_at": NOW + timedelta(minutes=15),
    }  # fmt: skip
    values.update(overrides)
    return SlotPayload(**values)


def test_round_trip_preserves_every_field():
    token = encode_slot(SECRET, payload())
    assert decode_slot(SECRET, token, 7, now=NOW) == payload()


def test_token_is_short_enough_for_a_chat_and_urlsafe():
    token = encode_slot(SECRET, payload())
    assert len(token) < 140 and all(ch.isalnum() or ch in "-_." for ch in token)


@pytest.mark.parametrize("mutate", [lambda t: t[:-2] + "AA", lambda t: "x" + t, lambda t: t.replace(".", ""), lambda t: "", lambda t: t + ".extra"])
def test_tampered_or_malformed_tokens_are_rejected(mutate):
    with pytest.raises(SlotTokenError):
        decode_slot(SECRET, mutate(encode_slot(SECRET, payload())), 7, now=NOW)


def test_a_token_signed_with_another_secret_is_rejected():
    with pytest.raises(SlotTokenError):
        decode_slot("otra-clave-" * 4, encode_slot(SECRET, payload()), 7, now=NOW)


def test_a_token_from_another_conversation_is_rejected():
    with pytest.raises(SlotTokenError):
        decode_slot(SECRET, encode_slot(SECRET, payload()), 8, now=NOW)


def test_an_expired_token_is_reported_as_expired():
    with pytest.raises(SlotTokenExpiredError):
        decode_slot(SECRET, encode_slot(SECRET, payload()), 7, now=NOW + timedelta(minutes=16))


# --- appointment_ref (spec 31) ----------------------------------------------------------------------


def ref(**overrides):
    from app.modules.agent.services.slot_token import AppointmentRefPayload

    values = {"conversation_id": 7, "patient_id": 3, "appointment_id": 11, "starts_at": NOW + timedelta(days=2), "expires_at": NOW + timedelta(minutes=15)}
    values.update(overrides)
    return AppointmentRefPayload(**values)


def test_appointment_ref_round_trip():
    from app.modules.agent.services.slot_token import decode_ref, encode_ref

    assert decode_ref(SECRET, encode_ref(SECRET, ref()), 7, now=NOW) == ref()


def test_slot_tokens_and_appointment_refs_are_not_interchangeable():
    from app.modules.agent.services.slot_token import decode_ref, encode_ref

    with pytest.raises(SlotTokenError):
        decode_ref(SECRET, encode_slot(SECRET, payload()), 7, now=NOW)
    with pytest.raises(SlotTokenError):
        decode_slot(SECRET, encode_ref(SECRET, ref()), 7, now=NOW)


def test_appointment_ref_rejects_other_conversations_tampering_and_expiry():
    from app.modules.agent.services.slot_token import decode_ref, encode_ref

    token = encode_ref(SECRET, ref())
    with pytest.raises(SlotTokenError):
        decode_ref(SECRET, token, 8, now=NOW)
    with pytest.raises(SlotTokenError):
        decode_ref(SECRET, token[:-2] + "AA", 7, now=NOW)
    with pytest.raises(SlotTokenExpiredError):
        decode_ref(SECRET, token, 7, now=NOW + timedelta(minutes=16))


def test_a_reschedule_slot_carries_its_appointment():
    token = encode_slot(SECRET, payload(appointment_id=11))
    assert decode_slot(SECRET, token, 7, now=NOW).appointment_id == 11
    assert decode_slot(SECRET, encode_slot(SECRET, payload()), 7, now=NOW).appointment_id == 0
