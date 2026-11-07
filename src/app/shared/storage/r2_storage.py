"""Almacenamiento de objetos en Cloudflare R2 mediante su API compatible con S3 (boto3).

Servicio reutilizable: no conoce WhatsApp ni ningún dominio. El bucket es privado; los objetos solo se
leen a través del backend o con URL temporales firmadas. Las claves (`key`) las decide quien llama.
"""

import logging
from functools import lru_cache
from typing import Any

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)


class StorageNotConfiguredError(AppError):
    status_code = 503
    default_message = "El almacenamiento de archivos no está configurado"


class StorageError(AppError):
    status_code = 502
    default_message = "No se pudo acceder al almacenamiento de archivos"


class StorageObjectNotFoundError(AppError):
    status_code = 404
    default_message = "No se encontró el archivo solicitado"


_NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}


class R2Storage:
    def __init__(self, bucket: str, client: BaseClient) -> None:
        self._bucket = bucket
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> "R2Storage":
        required = (
            settings.r2_endpoint,
            settings.r2_access_key_id,
            settings.r2_secret_access_key,
            settings.r2_bucket_name,
        )
        if not all(required):
            raise StorageNotConfiguredError()
        client = boto3.client(
            "s3",
            endpoint_url=settings.r2_endpoint,
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name=settings.r2_region or "auto",
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=30,
            ),
        )
        return cls(settings.r2_bucket_name, client)

    def upload(self, key: str, content: bytes, content_type: str) -> None:
        self._call("upload", key, self._client.put_object, Body=content, ContentType=content_type)

    def download(self, key: str) -> bytes:
        response = self._call("download", key, self._client.get_object)
        try:
            return response["Body"].read()
        except (BotoCoreError, OSError) as exc:
            logger.error("Storage read failed", extra={"event": "storage.read_failed", "storage_key": key})
            raise StorageError() from exc

    def exists(self, key: str) -> bool:
        try:
            self._call("exists", key, self._client.head_object)
        except StorageObjectNotFoundError:
            return False
        return True

    def delete(self, key: str) -> None:
        """Eliminar un objeto inexistente no es un error en S3/R2."""
        self._call("delete", key, self._client.delete_object)

    def presigned_url(self, key: str, expires_in: int = 300) -> str:
        """URL temporal de lectura: solo debe entregarse tras comprobar los permisos del usuario."""
        try:
            return self._client.generate_presigned_url(
                "get_object", Params={"Bucket": self._bucket, "Key": key}, ExpiresIn=expires_in
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError() from exc

    def _call(self, operation: str, key: str, method: Any, **kwargs: Any) -> Any:
        try:
            return method(Bucket=self._bucket, Key=key, **kwargs)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in _NOT_FOUND_CODES:
                raise StorageObjectNotFoundError() from exc
            # Solo se registra la operación y el código del proveedor: nunca credenciales ni contenido.
            logger.error(
                "Storage operation failed",
                extra={"event": "storage.failed", "operation": operation, "storage_key": key, "provider_code": code},
            )
            raise StorageError() from exc
        except BotoCoreError as exc:
            logger.error(
                "Storage unreachable",
                extra={"event": "storage.unreachable", "operation": operation, "storage_key": key},
            )
            raise StorageError() from exc


@lru_cache
def get_r2_storage() -> R2Storage:
    """Instancia única (el cliente de boto3 es seguro entre hilos). Falla con 503 si falta configuración."""
    return R2Storage.from_settings(get_settings())


class LazyR2Storage:
    """Delegado que crea el cliente de R2 al primer uso.

    Permite inyectar el almacenamiento en servicios que solo lo necesitan en algunas operaciones (el
    envío de texto no lo usa): sin configuración de R2 fallan únicamente las operaciones con archivos.
    """

    def upload(self, key: str, content: bytes, content_type: str) -> None:
        get_r2_storage().upload(key, content, content_type)

    def download(self, key: str) -> bytes:
        return get_r2_storage().download(key)

    def exists(self, key: str) -> bool:
        return get_r2_storage().exists(key)

    def delete(self, key: str) -> None:
        get_r2_storage().delete(key)

    def presigned_url(self, key: str, expires_in: int = 300) -> str:
        return get_r2_storage().presigned_url(key, expires_in)
