from datetime import datetime, timedelta, timezone

import pytest

from app.modules.conversations.services.conversation_service import phone_digits
from app.modules.whatsapp.clients.whatsapp_client import Recipient
from app.modules.whatsapp.services.media_service import build_storage_key
from app.modules.whatsapp.services.outbound_service import OutboundService, clean_file_name
from app.modules.whatsapp.whatsapp_constants import base_mime, kind_for_mime, matches_signature
from app.modules.whatsapp.whatsapp_exceptions import MediaValidationError
from app.modules.whatsapp.whatsapp_signature import compute_signature, is_valid_signature
from app.shared.pagination.cursor import InvalidCursorError, build_cursor_page, decode_cursor, encode_cursor

BODY = b'{"object":"whatsapp_business_account"}'


# --- firma del webhook -----------------------------------------------------------------------------------


def test_a_correct_signature_is_accepted():
    assert is_valid_signature("secreto", BODY, compute_signature("secreto", BODY))


@pytest.mark.parametrize(
    "header",
    [None, "", "sha256=", "sha256=deadbeef", "sha1=" + "0" * 40, compute_signature("otro-secreto", BODY), "no-es-una-firma"],
)
def test_wrong_or_missing_signatures_are_rejected(header):
    assert not is_valid_signature("secreto", BODY, header)


def test_a_modified_body_invalidates_the_signature():
    assert not is_valid_signature("secreto", BODY + b" ", compute_signature("secreto", BODY))


def test_without_app_secret_nothing_is_valid():
    assert not is_valid_signature("", BODY, compute_signature("", BODY))


# --- cursor ------------------------------------------------------------------------------------------------


def test_cursor_round_trip_keeps_instant_and_id():
    ts = datetime(2026, 11, 6, 12, 30, 15, 123456, tzinfo=timezone.utc)
    assert decode_cursor(encode_cursor(ts, 42)) == (ts, 42)


@pytest.mark.parametrize("cursor", ["", "!!!", "e30=", "bm90LWpzb24=", encode_cursor(datetime(2026, 1, 1, tzinfo=timezone.utc), 1)[:-4]])
def test_malformed_cursors_are_rejected(cursor):
    with pytest.raises(InvalidCursorError):
        decode_cursor(cursor)


def test_cursor_without_timezone_is_rejected():
    import base64
    import json

    raw = base64.urlsafe_b64encode(json.dumps({"t": "2026-01-01T00:00:00", "i": 1}).encode()).decode()
    with pytest.raises(InvalidCursorError):
        decode_cursor(raw)


def test_page_builder_points_before_the_window_when_it_is_exhausted():
    window_start = datetime(2026, 11, 5, tzinfo=timezone.utc)
    items, next_cursor, has_more = build_cursor_page(
        [(window_start, 1)], 5, key=lambda row: row, window_start=window_start, older_exists=lambda ts: True
    )
    assert has_more and decode_cursor(next_cursor) == (window_start, 0) and len(items) == 1


def test_page_builder_has_no_cursor_when_there_is_nothing_older():
    items, next_cursor, has_more = build_cursor_page(
        [], 5, key=lambda row: row, window_start=datetime.now(timezone.utc), older_exists=lambda ts: False
    )
    assert (items, next_cursor, has_more) == ([], None, False)


def test_page_builder_trims_the_extra_row_and_points_at_the_last_returned_item():
    base = datetime(2026, 11, 6, tzinfo=timezone.utc)
    rows = [(base - timedelta(minutes=i), 10 - i) for i in range(4)]
    items, next_cursor, has_more = build_cursor_page(rows, 3, key=lambda row: row)
    assert len(items) == 3 and has_more and decode_cursor(next_cursor) == rows[2]


# --- multimedia ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mime", "kind"),
    [("image/jpeg", "image"), ("image/png", "image"), ("audio/ogg; codecs=opus", "audio"), ("AUDIO/MPEG", "audio"),
     ("application/pdf", "document"), ("text/plain", "document"), ("video/mp4", None), ("image/gif", None),
     ("application/x-msdownload", None), ("", None), (None, None)],
)  # fmt: skip
def test_mime_types_map_to_message_kinds(mime, kind):
    assert kind_for_mime(mime) == kind


def test_base_mime_drops_parameters():
    assert base_mime("audio/ogg; codecs=opus") == "audio/ogg"


@pytest.mark.parametrize(
    ("mime", "content", "ok"),
    [("image/jpeg", b"\xff\xd8\xff\xe0data", True), ("image/jpeg", b"GIF89a", False),
     ("image/png", b"\x89PNG\r\n\x1a\nxx", True), ("image/png", b"<html>", False),
     ("image/webp", b"RIFF\x00\x00\x00\x00WEBPVP8 ", True), ("image/webp", b"RIFF\x00\x00\x00\x00WAVEfmt ", False),
     ("application/pdf", b"%PDF-1.7", True), ("application/pdf", b"MZ\x90\x00", False),
     ("audio/ogg", b"OggSxxxx", True), ("audio/ogg", b"ID3", False),
     ("text/plain", b"cualquier cosa", True)],
)  # fmt: skip
def test_file_signatures_must_match_the_declared_type(mime, content, ok):
    assert matches_signature(mime, content) is ok


def test_upload_validation_checks_type_extension_signature_and_size():
    validate = OutboundService._validate_upload
    assert validate(b"%PDF-1.4 ...", "application/pdf", "informe.PDF") == ("document", "application/pdf")
    for args in (
        (b"%PDF-", "video/mp4", "v.mp4"),  # tipo no admitido
        (b"", "application/pdf", "a.pdf"),  # vacío
        (b"%PDF-", "application/pdf", "a.exe"),  # extensión que no corresponde
        (b"%PDF-", "application/pdf", None),  # sin nombre
        (b"MZ", "application/pdf", "a.pdf"),  # contenido que no es PDF
        (b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024), "image/jpeg", "a.jpg"),  # imagen > 5 MB
    ):
        with pytest.raises(MediaValidationError):
            validate(*args)


def test_storage_keys_follow_the_agreed_layout_and_never_use_user_names():
    key = build_storage_key(7, 99, "image", "image/jpeg")
    prefix, name = key.rsplit("/", 1)
    assert prefix == "whatsapp/conversations/7/messages/99"
    assert name.endswith(".jpg") and len(name) == 32 + 4
    assert key != build_storage_key(7, 99, "image", "image/jpeg")  # nombre aleatorio


@pytest.mark.parametrize(
    ("name", "expected"),
    [("informe.pdf", "informe.pdf"), ("../../etc/passwd", "passwd"), ("C:\\temp\\foto.png", "foto.png"),
     ("a\x00b\x1f.txt", "ab.txt"), ("   ", None), (None, None), ("x" * 400 + ".pdf", ("x" * 400 + ".pdf")[:255])],
)  # fmt: skip
def test_display_file_names_are_sanitized(name, expected):
    assert clean_file_name(name) == expected


# --- contacto ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("phone", "digits"),
    [("+51 987-654-321", "51987654321"), ("987654321", "987654321"), ("12345", None), ("+1234567890123456", None),
     (None, None), ("sin numero", None)],
)  # fmt: skip
def test_phone_digits_normalizes_like_a_wa_id(phone, digits):
    assert phone_digits(phone) == digits


def test_recipient_is_a_number_or_a_bsuid():
    assert Recipient.from_contact_id("51987654321") == Recipient(wa_id="51987654321")
    assert Recipient.from_contact_id("PE.13491208655302741918") == Recipient(bsuid="PE.13491208655302741918")
