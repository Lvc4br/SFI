import asyncio
import hashlib
import re
import uuid
from dataclasses import dataclass
from functools import cached_property

import asyncpg

from sfi_worker.config import WorkerSettings


class PrivateObjectUnavailableError(RuntimeError):
    """The active job cannot access the requested private object."""


class PrivateObjectIntegrityError(RuntimeError):
    """The stored object does not match its trusted database metadata."""


@dataclass(frozen=True, slots=True)
class PrivateObjectContent:
    object_id: uuid.UUID
    content: bytes
    sha256: str
    size_bytes: int


class PrivateObjectReader:
    """Read one tenant-owned PDF referenced by a currently leased worker job."""

    def __init__(self, pool: asyncpg.Pool, settings: WorkerSettings, client=None):
        self.pool = pool
        self.settings = settings
        self._client = client

    @cached_property
    def client(self):
        if self._client is not None:
            return self._client
        required = (
            self.settings.storage_endpoint_url,
            self.settings.storage_bucket,
            self.settings.storage_access_key_id,
            self.settings.storage_secret_access_key,
        )
        if not all(required):
            raise PrivateObjectUnavailableError("Private object storage is not configured.")
        import boto3
        from botocore.config import Config

        return boto3.client(
            "s3",
            endpoint_url=self.settings.storage_endpoint_url,
            region_name=self.settings.storage_region,
            aws_access_key_id=self.settings.storage_access_key_id,
            aws_secret_access_key=self.settings.storage_secret_access_key,
            config=Config(
                connect_timeout=5,
                read_timeout=20,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )

    async def read_for_job(
        self,
        *,
        job_id: uuid.UUID,
        user_id: uuid.UUID,
        object_id: uuid.UUID,
        lease_token: uuid.UUID,
    ) -> PrivateObjectContent:
        async with self.pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                SELECT object_key, sha256, size_bytes, content_type
                FROM private_objects
                WHERE id = $1
                  AND user_id = $2
                  AND deleted_at IS NULL
                  AND (expires_at IS NULL OR expires_at > now())
                  AND EXISTS (
                      SELECT 1
                      FROM worker_jobs AS job
                      WHERE job.id = $3
                        AND job.user_id = $2
                        AND job.status = 'processing'
                        AND job.locked_until > now()
                        AND job.lease_token = $4
                        AND job.payload ->> 'private_object_id' = private_objects.id::text
                  )
                LIMIT 1
                """,
                object_id,
                user_id,
                job_id,
                lease_token,
            )
        if row is None:
            raise PrivateObjectUnavailableError("Private object is not available to this active job.")

        object_key = row["object_key"]
        if not re.fullmatch(rf"users/{user_id.hex}/[0-9a-f]{{32}}", object_key):
            raise PrivateObjectIntegrityError("Private object key violates tenant ownership.")
        expected_size = int(row["size_bytes"])
        if expected_size < 1 or expected_size > self.settings.storage_max_file_bytes:
            raise PrivateObjectIntegrityError("Private object size exceeds the configured limit.")
        if row["content_type"] != "application/pdf" or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            raise PrivateObjectIntegrityError("Private object metadata is invalid.")

        response = await asyncio.to_thread(
            self.client.get_object,
            Bucket=self.settings.storage_bucket,
            Key=object_key,
        )
        body = response.get("Body")
        if body is None:
            raise PrivateObjectIntegrityError("Private object response has no body.")
        try:
            content = await asyncio.to_thread(body.read, self.settings.storage_max_file_bytes + 1)
        finally:
            close = getattr(body, "close", None)
            if close is not None:
                await asyncio.to_thread(close)

        if len(content) != expected_size or len(content) > self.settings.storage_max_file_bytes:
            raise PrivateObjectIntegrityError("Private object size does not match its metadata.")
        if not content.startswith(b"%PDF-"):
            raise PrivateObjectIntegrityError("Private object is not a PDF.")
        digest = hashlib.sha256(content).hexdigest()
        if digest != row["sha256"]:
            raise PrivateObjectIntegrityError("Private object checksum mismatch.")
        return PrivateObjectContent(
            object_id=object_id,
            content=content,
            sha256=digest,
            size_bytes=len(content),
        )
