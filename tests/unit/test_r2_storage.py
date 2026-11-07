"""R2Storage con respuestas de S3 simuladas por el `Stubber` de botocore (sin red ni credenciales)."""

import io

import boto3
import pytest
from botocore.client import Config
from botocore.response import StreamingBody
from botocore.stub import Stubber

from app.core.config import Settings
from app.shared.storage.r2_storage import (
    LazyR2Storage,
    R2Storage,
    StorageError,
    StorageNotConfiguredError,
    StorageObjectNotFoundError,
)

BUCKET = "clinica-privada"
KEY = "whatsapp/conversations/1/messages/2/archivo.pdf"


@pytest.fixture
def stubbed():
    client = boto3.client(
        "s3",
        endpoint_url="https://cuenta.r2.cloudflarestorage.com",
        region_name="auto",
        aws_access_key_id="id",
        aws_secret_access_key="secreto",
        config=Config(signature_version="s3v4"),
    )
    with Stubber(client) as stubber:
        yield R2Storage(BUCKET, client), stubber
        stubber.assert_no_pending_responses()


def test_upload_sends_the_content_with_its_type_to_the_private_bucket(stubbed):
    storage, stubber = stubbed
    stubber.add_response(
        "put_object", {}, {"Bucket": BUCKET, "Key": KEY, "Body": b"%PDF-", "ContentType": "application/pdf"}
    )
    storage.upload(KEY, b"%PDF-", "application/pdf")


def test_download_returns_the_bytes(stubbed):
    storage, stubber = stubbed
    body = StreamingBody(io.BytesIO(b"contenido"), 9)
    stubber.add_response("get_object", {"Body": body}, {"Bucket": BUCKET, "Key": KEY})
    assert storage.download(KEY) == b"contenido"


def test_a_missing_object_is_reported_as_not_found(stubbed):
    storage, stubber = stubbed
    stubber.add_client_error("get_object", "NoSuchKey", http_status_code=404)
    with pytest.raises(StorageObjectNotFoundError):
        storage.download(KEY)


def test_exists_uses_head_object(stubbed):
    storage, stubber = stubbed
    stubber.add_response("head_object", {}, {"Bucket": BUCKET, "Key": KEY})
    stubber.add_client_error("head_object", "404", http_status_code=404)
    assert storage.exists(KEY) is True
    assert storage.exists(KEY) is False


def test_delete_removes_the_object(stubbed):
    storage, stubber = stubbed
    stubber.add_response("delete_object", {}, {"Bucket": BUCKET, "Key": KEY})
    storage.delete(KEY)


def test_provider_errors_are_wrapped_without_leaking_details(stubbed, caplog):
    storage, stubber = stubbed
    stubber.add_client_error("put_object", "AccessDenied", "Cuenta 1234 sin permiso", http_status_code=403)
    with caplog.at_level("ERROR", logger="app.shared.storage.r2_storage"), pytest.raises(StorageError) as error:
        storage.upload(KEY, b"x", "text/plain")
    assert "1234" not in error.value.message
    record = caplog.records[-1]
    assert (record.event, record.operation, record.provider_code) == ("storage.failed", "upload", "AccessDenied")
    assert "secreto" not in caplog.text and "1234" not in caplog.text


def test_presigned_urls_are_temporary_and_signed(stubbed):
    storage, _ = stubbed
    url = storage.presigned_url(KEY, expires_in=120)
    assert url.startswith(f"https://cuenta.r2.cloudflarestorage.com/{BUCKET}/")
    assert "X-Amz-Expires=120" in url and "X-Amz-Signature=" in url


def test_from_settings_requires_the_whole_r2_configuration():
    with pytest.raises(StorageNotConfiguredError):
        R2Storage.from_settings(Settings(r2_account_id="cuenta"))
    configured = Settings(
        r2_account_id="cuenta", r2_access_key_id="id", r2_secret_access_key="secreto", r2_bucket_name=BUCKET
    )
    assert configured.r2_endpoint == "https://cuenta.r2.cloudflarestorage.com"
    assert isinstance(R2Storage.from_settings(configured), R2Storage)


def test_an_explicit_endpoint_overrides_the_derived_one():
    assert Settings(r2_account_id="cuenta", r2_endpoint_url="https://otro.example").r2_endpoint == "https://otro.example"


def test_lazy_storage_fails_only_when_used_without_configuration(monkeypatch):
    from app.shared.storage import r2_storage

    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME", "R2_ENDPOINT_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(r2_storage, "get_settings", lambda: Settings())
    r2_storage.get_r2_storage.cache_clear()
    lazy = LazyR2Storage()  # crearlo no exige configuración
    with pytest.raises(StorageNotConfiguredError):
        lazy.upload("k", b"x", "text/plain")
