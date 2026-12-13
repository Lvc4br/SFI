import asyncio
import logging
import re

import asyncpg
import boto3
from botocore.config import Config

from sfi_worker.config import WorkerSettings

logger = logging.getLogger(__name__)
OBJECT_KEY_PATTERN = re.compile(r"^users/([0-9a-f]{32})/([0-9a-f]{32})$")
CLEANUP_BATCH_SIZE = 25
CLEANUP_CONCURRENCY = 5


async def cleanup_expired_private_objects(
    pool: asyncpg.Pool,
    settings: WorkerSettings,
) -> int:
    if not all(
        (
            settings.storage_endpoint_url,
            settings.storage_bucket,
            settings.storage_access_key_id,
            settings.storage_secret_access_key,
        )
    ):
        return 0

    storage = boto3.client(
        "s3",
        endpoint_url=settings.storage_endpoint_url,
        region_name=settings.storage_region,
        aws_access_key_id=settings.storage_access_key_id,
        aws_secret_access_key=settings.storage_secret_access_key,
        config=Config(
            connect_timeout=5,
            read_timeout=20,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )

    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """
            SELECT id, user_id, object_key
            FROM private_objects
            WHERE deleted_at IS NULL
              AND expires_at IS NOT NULL
              AND expires_at <= now()
              AND NOT EXISTS (
                  SELECT 1
                  FROM worker_jobs AS job
                  WHERE job.user_id = private_objects.user_id
                    AND job.payload ->> 'private_object_id' = private_objects.id::text
                    AND job.status IN ('queued', 'processing')
              )
            ORDER BY expires_at ASC
            LIMIT $1
            """,
            CLEANUP_BATCH_SIZE,
        )

    async def delete_one(row: asyncpg.Record) -> bool:
        object_id = row["id"]
        user_id = row["user_id"]
        object_key = row["object_key"]
        expected_key = f"users/{user_id.hex}/{object_id.hex}"
        match = OBJECT_KEY_PATTERN.fullmatch(object_key)
        if not match or object_key != expected_key:
            logger.error("private_object_cleanup_key_rejected object_id=%s", object_id)
            return False

        try:
            await asyncio.to_thread(
                storage.delete_object,
                Bucket=settings.storage_bucket,
                Key=object_key,
            )
        except Exception:
            logger.warning("private_object_cleanup_storage_failed object_id=%s", object_id)
            return False

        try:
            async with pool.acquire() as connection:
                async with connection.transaction():
                    # The tenant policy remains active for the worker. Scope each
                    # cleanup mutation to the owner of the object being processed.
                    await connection.execute(
                        "SELECT set_config('app.user_id', $1, true)",
                        str(user_id),
                    )
                    command = await connection.execute(
                        """
                        UPDATE private_objects
                        SET deleted_at = now()
                        WHERE id = $1
                          AND deleted_at IS NULL
                          AND expires_at IS NOT NULL
                          AND expires_at <= now()
                          AND NOT EXISTS (
                              SELECT 1
                              FROM worker_jobs AS job
                              WHERE job.user_id = private_objects.user_id
                                AND job.payload ->> 'private_object_id' = private_objects.id::text
                                AND job.status IN ('queued', 'processing')
                          )
                        """,
                        object_id,
                    )
            if command != "UPDATE 1":
                logger.warning("private_object_cleanup_state_changed object_id=%s", object_id)
                return False
            return True
        except Exception:
            logger.error("private_object_cleanup_db_update_failed object_id=%s", object_id)
            return False

    removed = 0
    for offset in range(0, len(rows), CLEANUP_CONCURRENCY):
        batch = rows[offset : offset + CLEANUP_CONCURRENCY]
        results = await asyncio.gather(*(delete_one(row) for row in batch))
        removed += sum(results)

    return removed
