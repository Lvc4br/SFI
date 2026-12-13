import asyncio
import logging
import random
import signal

import asyncpg

from sfi_worker.config import WorkerSettings
from sfi_worker.errors import PermanentJobError
from sfi_worker.pdf_extraction import register_pdf_extraction_handler
from sfi_worker.private_object_cleanup import cleanup_expired_private_objects
from sfi_worker.queue import ClaimedJob, WorkerQueue
from sfi_worker.registry import get_handler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sfi.worker")


def retry_delay(attempt: int) -> float:
    base = 2.0 ** min(max(attempt - 1, 0), 8)
    return min(300.0, base * random.uniform(0.8, 1.2))


async def process_job(queue: WorkerQueue, job: ClaimedJob) -> None:
    handler = get_handler(job.task_type)
    if handler is None:
        await queue.fail_or_retry(job, "unsupported_task_type", 0, permanent=True)
        logger.error("job_failed job_id=%s code=unsupported_task_type", job.id)
        return

    task = asyncio.create_task(handler(job))
    heartbeat_interval = max(3.0, queue.lease_seconds / 3)
    try:
        while not task.done():
            done, _ = await asyncio.wait({task}, timeout=heartbeat_interval)
            if done:
                break
            if not await queue.heartbeat(job):
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                logger.warning("job_lease_lost job_id=%s", job.id)
                return
        await task
    except asyncio.CancelledError:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        raise
    except PermanentJobError as exc:
        failed = await queue.fail_or_retry(job, exc.code, 0, permanent=True)
        logger.error(
            "job_failed job_id=%s code=%s lease_updated=%s",
            job.id,
            exc.code,
            failed,
        )
        return
    except Exception:
        await queue.fail_or_retry(
            job,
            "handler_error",
            retry_delay(job.attempts),
        )
        logger.exception("job_retry_scheduled job_id=%s attempt=%s", job.id, job.attempts)
        return

    if await queue.complete(job):
        logger.info("job_succeeded job_id=%s task_type=%s", job.id, job.task_type)
    else:
        logger.warning("job_completion_rejected job_id=%s", job.id)


async def serve(settings: WorkerSettings, stop: asyncio.Event) -> None:
    async def assume_worker_role(connection: asyncpg.Connection) -> None:
        await connection.execute('SET ROLE "sfi_worker"')

    pool = await asyncpg.create_pool(
        settings.database_url,
        min_size=settings.pool_min_size,
        max_size=settings.pool_max_size,
        init=assume_worker_role,
        command_timeout=30,
    )
    queue = WorkerQueue(pool, settings.worker_id, settings.lease_seconds)
    try:
        pdf_handler_registered = register_pdf_extraction_handler(pool, settings)
        logger.info(
            "worker_started worker_id=%s pdf_handler_registered=%s",
            settings.worker_id,
            pdf_handler_registered,
        )
        last_cleanup_at = 0.0
        loop = asyncio.get_running_loop()
        while not stop.is_set():
            try:
                if loop.time() - last_cleanup_at >= 3600:
                    try:
                        removed = await cleanup_expired_private_objects(pool, settings)
                        if removed:
                            logger.info("private_objects_expired_removed count=%s", removed)
                    except Exception:
                        logger.error("private_object_cleanup_cycle_failed")
                    last_cleanup_at = loop.time()

                job = await queue.claim_one()
                if job is None:
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=settings.poll_interval_seconds)
                    except TimeoutError:
                        pass
                    continue
                logger.info(
                    "job_claimed job_id=%s task_type=%s attempt=%s",
                    job.id,
                    job.task_type,
                    job.attempts,
                )
                await process_job(queue, job)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("worker_loop_error")
                try:
                    await asyncio.wait_for(stop.wait(), timeout=settings.poll_interval_seconds)
                except TimeoutError:
                    pass
    finally:
        await pool.close()
        logger.info("worker_stopped worker_id=%s", settings.worker_id)


def run() -> None:
    settings = WorkerSettings.from_env()
    stop = asyncio.Event()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    try:
        loop.run_until_complete(serve(settings, stop))
    finally:
        loop.close()


if __name__ == "__main__":
    run()
