import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import asyncpg


@dataclass(frozen=True)
class ClaimedJob:
    id: Any
    user_id: Any
    task_type: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    locked_until: datetime
    lease_token: uuid.UUID


class WorkerQueue:
    """PostgreSQL queue operations; the connection pool must SET ROLE sfi_worker."""

    def __init__(self, pool: asyncpg.Pool, worker_id: str, lease_seconds: int = 60):
        self.pool = pool
        self.worker_id = worker_id
        self.lease_seconds = lease_seconds

    async def claim_one(self) -> ClaimedJob | None:
        async with self.pool.acquire() as connection:
            async with connection.transaction():
                await connection.execute(
                    """
                    UPDATE worker_jobs
                    SET status = CASE
                            WHEN attempts >= max_attempts THEN 'failed'
                            ELSE 'queued'
                        END,
                        available_at = CASE
                            WHEN attempts >= max_attempts THEN available_at
                            ELSE now()
                        END,
                        locked_by = NULL,
                        locked_until = NULL,
                        lease_token = NULL,
                        last_error_code = 'lease_expired',
                        finished_at = CASE
                            WHEN attempts >= max_attempts THEN now()
                            ELSE NULL
                        END
                    WHERE status = 'processing'
                      AND locked_until <= now()
                    """
                )
                row = await connection.fetchrow(
                    """
                    WITH candidate AS (
                        SELECT id
                        FROM worker_jobs
                        WHERE status = 'queued'
                          AND available_at <= now()
                          AND attempts < max_attempts
                        ORDER BY available_at, created_at, id
                        FOR UPDATE SKIP LOCKED
                        LIMIT 1
                    )
                    UPDATE worker_jobs AS job
                    SET status = 'processing',
                        attempts = job.attempts + 1,
                        locked_by = $1,
                        locked_until = now() + ($2 * interval '1 second'),
                        lease_token = $3,
                        started_at = COALESCE(job.started_at, now())
                    FROM candidate
                    WHERE job.id = candidate.id
                    RETURNING job.id, job.user_id, job.task_type, job.payload,
                              job.attempts, job.max_attempts, job.locked_until, job.lease_token
                    """,
                    self.worker_id,
                    self.lease_seconds,
                    uuid.uuid4(),
                )
        return ClaimedJob(**dict(row)) if row else None

    async def heartbeat(self, job: ClaimedJob) -> bool:
        async with self.pool.acquire() as connection:
            result = await connection.execute(
                """
                UPDATE worker_jobs
                SET locked_until = now() + ($4 * interval '1 second')
                WHERE id = $1
                  AND status = 'processing'
                  AND locked_by = $2
                  AND lease_token = $3
                  AND locked_until > now()
                """,
                job.id,
                self.worker_id,
                job.lease_token,
                self.lease_seconds,
            )
        return result == "UPDATE 1"

    async def complete(self, job: ClaimedJob) -> bool:
        async with self.pool.acquire() as connection:
            result = await connection.execute(
                """
                UPDATE worker_jobs
                SET status = 'succeeded',
                    locked_by = NULL,
                    locked_until = NULL,
                    lease_token = NULL,
                    finished_at = now(),
                    last_error_code = NULL
                WHERE id = $1
                  AND status = 'processing'
                  AND locked_by = $2
                  AND lease_token = $3
                  AND locked_until > now()
                """,
                job.id,
                self.worker_id,
                job.lease_token,
            )
        return result == "UPDATE 1"

    async def fail_or_retry(
        self,
        job: ClaimedJob,
        error_code: str,
        retry_delay_seconds: float,
        permanent: bool = False,
    ) -> bool:
        async with self.pool.acquire() as connection:
            result = await connection.execute(
                """
                UPDATE worker_jobs
                SET status = CASE
                        WHEN $4 OR attempts >= max_attempts THEN 'failed'
                        ELSE 'queued'
                    END,
                    available_at = CASE
                        WHEN $4 OR attempts >= max_attempts THEN available_at
                        ELSE now() + ($5 * interval '1 second')
                    END,
                    locked_by = NULL,
                    locked_until = NULL,
                    lease_token = NULL,
                    last_error_code = $3,
                    finished_at = CASE
                        WHEN $4 OR attempts >= max_attempts THEN now()
                        ELSE NULL
                    END
                WHERE id = $1
                  AND status = 'processing'
                  AND locked_by = $2
                  AND lease_token = $6
                  AND locked_until > now()
                """,
                job.id,
                self.worker_id,
                error_code[:80],
                permanent,
                max(0.0, retry_delay_seconds),
                job.lease_token,
            )
        return result == "UPDATE 1"
