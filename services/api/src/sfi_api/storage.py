import asyncio
import hashlib
import re
import uuid
from dataclasses import dataclass
from functools import cached_property

from sfi_api.config import get_settings


class StorageNotConfiguredError(RuntimeError):
    pass


class InvalidStorageObjectError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class StoredObject:
    object_key: str
    size_bytes: int
    sha256: str
    content_type: str


class PrivateObjectStorage:
    """Private S3-compatible storage; object keys never contain user filenames."""

    def __init__(self, client=None, *, bucket: str | None = None, max_bytes: int | None = None):
        settings = get_settings()
        self.bucket = bucket or settings.storage_bucket
        self.max_bytes = max_bytes or settings.storage_max_file_bytes
        self._client = client
        if not self.bucket:
            raise StorageNotConfiguredError("Armazenamento privado não configurado.")

    @cached_property
    def client(self):
        if self._client is not None:
            return self._client
        settings = get_settings()
        required = (
            settings.storage_endpoint_url,
            settings.storage_access_key_id,
            settings.storage_secret_access_key,
        )
        if not all(required):
            raise StorageNotConfiguredError("Credenciais do armazenamento privado incompletas.")
        try:
            import boto3
        except ImportError as exc:
            raise StorageNotConfiguredError("Dependência de armazenamento indisponível.") from exc
        return boto3.client(
            "s3",
            endpoint_url=settings.storage_endpoint_url,
            region_name=settings.storage_region,
            aws_access_key_id=settings.storage_access_key_id,
            aws_secret_access_key=settings.storage_secret_access_key,
        )

    async def put(self, *, user_id: uuid.UUID, content: bytes, content_type: str) -> StoredObject:
        if not content or len(content) > self.max_bytes:
            raise InvalidStorageObjectError("Arquivo vazio ou acima do limite permitido.")
        if content_type != "application/pdf" or not content.startswith(b"%PDF-"):
            raise InvalidStorageObjectError("Somente arquivos PDF válidos são aceitos.")
        digest = hashlib.sha256(content).hexdigest()
        object_key = f"users/{user_id.hex}/{uuid.uuid4().hex}"
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Key=object_key,
            Body=content,
            ContentLength=len(content),
            ContentType="application/pdf",
            Metadata={"sha256": digest},
            ServerSideEncryption="AES256",
        )
        return StoredObject(
            object_key=object_key,
            size_bytes=len(content),
            sha256=digest,
            content_type="application/pdf",
        )

    async def delete(self, *, object_key: str, user_id: uuid.UUID) -> None:
        prefix = f"users/{user_id.hex}/"
        if not object_key.startswith(prefix) or not re.fullmatch(
            rf"users/{user_id.hex}/[0-9a-f]{{32}}", object_key
        ):
            raise InvalidStorageObjectError("Referência de objeto inválida.")
        await asyncio.to_thread(
            self.client.delete_object,
            Bucket=self.bucket,
            Key=object_key,
        )
