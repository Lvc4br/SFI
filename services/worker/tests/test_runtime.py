import pytest

from sfi_worker.main import retry_delay
from sfi_worker.registry import clear_handlers_for_tests, get_handler, register_handler


@pytest.fixture(autouse=True)
def reset_registry():
    clear_handlers_for_tests()
    yield
    clear_handlers_for_tests()


@pytest.mark.parametrize(("attempt", "expected"), [(1, 1), (2, 2), (3, 4), (4, 8), (9, 256), (10, 256)])
def test_retry_delay_grows_exponentially_and_is_capped(monkeypatch, attempt, expected):
    monkeypatch.setattr("sfi_worker.main.random.uniform", lambda low, high: 1.0)
    assert retry_delay(attempt) == expected


@pytest.mark.asyncio
async def test_handler_registry_requires_explicit_versioned_registration():
    async def handler(job):
        return None

    assert get_handler("bank_statement.pdf.extract.v1") is None
    register_handler("bank_statement.pdf.extract.v1", handler)
    assert get_handler("bank_statement.pdf.extract.v1") is handler

    with pytest.raises(ValueError, match="já registrado"):
        register_handler("bank_statement.pdf.extract.v1", handler)


def test_retry_delay_applies_jitter_without_exceeding_cap(monkeypatch):
    monkeypatch.setattr("sfi_worker.main.random.uniform", lambda low, high: 1.2)
    assert retry_delay(10) == 300


@pytest.mark.asyncio
async def test_permanent_handler_failure_is_not_retried(monkeypatch):
    from sfi_worker.errors import PermanentJobError
    from sfi_worker.main import process_job
    from sfi_worker.queue import ClaimedJob

    class Queue:
        lease_seconds = 60

        def __init__(self):
            self.failure = None

        async def fail_or_retry(self, job, error_code, delay, permanent=False):
            self.failure = (job.id, error_code, delay, permanent)
            return True

        async def heartbeat(self, _job):
            return True

        async def complete(self, _job):
            raise AssertionError("A permanently failed job must not be completed.")

    async def handler(_job):
        raise PermanentJobError("encrypted_pdf_unsupported")

    register_handler("test.permanent.v1", handler)
    job = ClaimedJob(
        id="job-1",
        user_id="user-1",
        task_type="test.permanent.v1",
        payload={},
        attempts=1,
        max_attempts=5,
        locked_until=None,
        lease_token="lease-1",
    )
    queue = Queue()

    await process_job(queue, job)

    assert queue.failure == ("job-1", "encrypted_pdf_unsupported", 0, True)
