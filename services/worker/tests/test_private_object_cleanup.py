import uuid

import pytest

from sfi_worker.config import WorkerSettings
from sfi_worker.private_object_cleanup import cleanup_expired_private_objects


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows
        self.select_query = ""
        self.update_query = ""
        self.update_args = None
        self.tenant_context = None

    async def fetch(self, query, limit):
        self.select_query = query
        assert limit == 25
        return self.rows

    async def execute(self, query, *args):
        if "set_config('app.user_id'" in query:
            self.tenant_context = args[0]
            return "SELECT 1"
        self.update_query = query
        self.update_args = args
        return "UPDATE 1"


class FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, *_args):
        return None

    def transaction(self):
        return FakeTransaction()


class FakePool:
    def __init__(self, rows):
        self.connection = FakeConnection(rows)

    def acquire(self):
        return FakeAcquire(self.connection)


class FakeStorage:
    def __init__(self):
        self.deleted = []

    def delete_object(self, **kwargs):
        self.deleted.append(kwargs)


def settings():
    return WorkerSettings(
        database_url="postgresql://worker:secret@localhost/sfi",
        worker_id="cleanup-test",
        storage_endpoint_url="https://storage.example.invalid",
        storage_bucket="private-documents",
        storage_access_key_id="access",
        storage_secret_access_key="secret",
    )


@pytest.mark.asyncio
async def test_cleanup_deletes_only_expired_safe_tenant_keys(monkeypatch):
    import sfi_worker.private_object_cleanup as module

    user_id = uuid.uuid4()
    object_id = uuid.uuid4()
    row = {
        "id": object_id,
        "user_id": user_id,
        "object_key": f"users/{user_id.hex}/{object_id.hex}",
    }
    pool = FakePool([row])
    storage = FakeStorage()
    monkeypatch.setattr(module.boto3, "client", lambda *_args, **_kwargs: storage)

    removed = await cleanup_expired_private_objects(pool, settings())

    assert removed == 1
    assert storage.deleted == [{
        "Bucket": "private-documents",
        "Key": row["object_key"],
    }]
    assert "expires_at <= now()" in pool.connection.select_query
    assert "job.status IN ('queued', 'processing')" in pool.connection.select_query
    assert "UPDATE private_objects" in pool.connection.update_query
    assert pool.connection.tenant_context == str(user_id)
    assert pool.connection.update_args == (object_id,)


@pytest.mark.asyncio
async def test_cleanup_refuses_unexpected_object_key(monkeypatch):
    import sfi_worker.private_object_cleanup as module

    row = {
        "id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "object_key": "untrusted/other/path",
    }
    pool = FakePool([row])
    storage = FakeStorage()
    monkeypatch.setattr(module.boto3, "client", lambda *_args, **_kwargs: storage)

    removed = await cleanup_expired_private_objects(pool, settings())

    assert removed == 0
    assert storage.deleted == []
    assert pool.connection.update_query == ""
