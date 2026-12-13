import uuid
from datetime import UTC, datetime

import pytest

from sfi_worker.queue import ClaimedJob, WorkerQueue


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakeConnection:
    def __init__(self, row=None, execute_result="UPDATE 1"):
        self.row = row
        self.execute_result = execute_result
        self.executions = []
        self.fetches = []

    def transaction(self):
        return FakeTransaction()

    async def execute(self, query, *args):
        self.executions.append((query, args))
        return self.execute_result

    async def fetchrow(self, query, *args):
        self.fetches.append((query, args))
        return self.row


class FakePool:
    def __init__(self, connection):
        self.connection = connection

    def acquire(self):
        return FakeAcquire(self.connection)


def make_job():
    return ClaimedJob(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        task_type="test.noop.v1",
        payload={"object_key": "private/test/object"},
        attempts=1,
        max_attempts=5,
        locked_until=datetime.now(UTC),
        lease_token=uuid.uuid4(),
    )


@pytest.mark.asyncio
async def test_claim_creates_unique_fencing_token_and_returns_it():
    job = make_job()
    row = {
        "id": job.id,
        "user_id": job.user_id,
        "task_type": job.task_type,
        "payload": job.payload,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "locked_until": job.locked_until,
        "lease_token": job.lease_token,
    }
    connection = FakeConnection(row=row)
    queue = WorkerQueue(FakePool(connection), "worker-a", lease_seconds=45)

    claimed = await queue.claim_one()

    assert claimed == job
    claim_sql, args = connection.fetches[0]
    assert "FOR UPDATE SKIP LOCKED" in claim_sql
    assert "lease_token = $3" in claim_sql
    assert args[0] == "worker-a"
    assert args[1] == 45
    assert isinstance(args[2], uuid.UUID)
    recovery_sql = connection.executions[0][0]
    assert "lease_token = NULL" in recovery_sql


@pytest.mark.asyncio
async def test_heartbeat_is_fenced_by_job_token_and_uses_fourth_parameter_for_lease():
    job = make_job()
    connection = FakeConnection()
    queue = WorkerQueue(FakePool(connection), "worker-a", lease_seconds=45)

    assert await queue.heartbeat(job)

    sql, args = connection.executions[0]
    assert "lease_token = $3" in sql
    assert "$4 * interval '1 second'" in sql
    assert args == (job.id, "worker-a", job.lease_token, 45)


@pytest.mark.asyncio
async def test_complete_and_retry_require_the_current_lease_token():
    job = make_job()
    connection = FakeConnection()
    queue = WorkerQueue(FakePool(connection), "worker-a", lease_seconds=45)

    assert await queue.complete(job)
    complete_sql, complete_args = connection.executions[0]
    assert "lease_token = $3" in complete_sql
    assert complete_args == (job.id, "worker-a", job.lease_token)

    assert await queue.fail_or_retry(job, "handler_error", 8.0)
    retry_sql, retry_args = connection.executions[1]
    assert "lease_token = $6" in retry_sql
    assert retry_args == (
        job.id,
        "worker-a",
        "handler_error",
        False,
        8.0,
        job.lease_token,
    )


@pytest.mark.asyncio
async def test_expired_or_replaced_lease_cannot_be_completed():
    job = make_job()
    connection = FakeConnection(execute_result="UPDATE 0")
    queue = WorkerQueue(FakePool(connection), "worker-a", lease_seconds=45)

    assert await queue.complete(job) is False
