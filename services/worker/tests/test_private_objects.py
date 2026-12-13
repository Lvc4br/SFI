import hashlib
import io
import uuid

import pytest

from sfi_worker.config import WorkerSettings
from sfi_worker.private_objects import (
    PrivateObjectIntegrityError,
    PrivateObjectReader,
    PrivateObjectUnavailableError,
)


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakeConnection:
    def __init__(self, row):
        self.row = row
        self.queries = []

    async def fetchrow(self, query, *args):
        self.queries.append((query, args))
        return self.row


class FakePool:
    def __init__(self, connection):
        self.connection = connection

    def acquire(self):
        return FakeAcquire(self.connection)


class FakeBody(io.BytesIO):
    pass


class FakeS3:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def get_object(self, **kwargs):
        self.calls.append(kwargs)
        return {"Body": FakeBody(self.content)}


def make_settings(max_bytes=1024):
    return WorkerSettings(
        database_url="postgresql://worker:test@localhost/sfi",
        worker_id="worker-test",
        storage_bucket="private-documents",
        storage_max_file_bytes=max_bytes,
    )


def make_row(user_id, content, *, digest=None, size=None):
    return {
        "object_key": f"users/{user_id.hex}/" + "a" * 32,
        "sha256": digest or hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content) if size is None else size,
        "content_type": "application/pdf",
    }


@pytest.mark.asyncio
async def test_reads_only_job_linked_private_pdf_and_verifies_checksum():
    user_id = uuid.uuid4()
    object_id = uuid.uuid4()
    job_id = uuid.uuid4()
    lease_token = uuid.uuid4()
    content = b"%PDF-1.7\nprivate statement"
    connection = FakeConnection(make_row(user_id, content))
    s3 = FakeS3(content)
    reader = PrivateObjectReader(FakePool(connection), make_settings(), s3)

    result = await reader.read_for_job(job_id=job_id, user_id=user_id, object_id=object_id, lease_token=lease_token)

    assert result.object_id == object_id
    assert result.content == content
    assert result.sha256 == hashlib.sha256(content).hexdigest()
    assert result.size_bytes == len(content)
    query, args = connection.queries[0]
    assert "job.status = 'processing'" in query
    assert "job.locked_until > now()" in query
    assert "job.payload ->> 'private_object_id'" in query
    assert args == (object_id, user_id, job_id, lease_token)
    assert s3.calls == [{"Bucket": "private-documents", "Key": f"users/{user_id.hex}/" + "a" * 32}]


@pytest.mark.asyncio
async def test_rejects_object_not_authorized_by_active_job():
    connection = FakeConnection(None)
    reader = PrivateObjectReader(FakePool(connection), make_settings(), FakeS3(b"%PDF-1.7"))

    with pytest.raises(PrivateObjectUnavailableError):
        await reader.read_for_job(job_id=uuid.uuid4(), user_id=uuid.uuid4(), object_id=uuid.uuid4(), lease_token=uuid.uuid4())


@pytest.mark.asyncio
async def test_rejects_checksum_mismatch():
    user_id = uuid.uuid4()
    content = b"%PDF-1.7\nmodified"
    row = make_row(user_id, content, digest="0" * 64)
    reader = PrivateObjectReader(FakePool(FakeConnection(row)), make_settings(), FakeS3(content))

    with pytest.raises(PrivateObjectIntegrityError, match="checksum"):
        await reader.read_for_job(job_id=uuid.uuid4(), user_id=user_id, object_id=uuid.uuid4(), lease_token=uuid.uuid4())


@pytest.mark.asyncio
async def test_rejects_size_mismatch_and_oversized_content():
    user_id = uuid.uuid4()
    content = b"%PDF-1.7\nlarge"
    row = make_row(user_id, content, size=len(content) + 1)
    reader = PrivateObjectReader(FakePool(FakeConnection(row)), make_settings(), FakeS3(content))

    with pytest.raises(PrivateObjectIntegrityError, match="size"):
        await reader.read_for_job(job_id=uuid.uuid4(), user_id=user_id, object_id=uuid.uuid4(), lease_token=uuid.uuid4())


@pytest.mark.asyncio
async def test_rejects_non_pdf_even_when_metadata_claims_pdf():
    user_id = uuid.uuid4()
    content = b"not-a-pdf"
    reader = PrivateObjectReader(
        FakePool(FakeConnection(make_row(user_id, content))),
        make_settings(),
        FakeS3(content),
    )

    with pytest.raises(PrivateObjectIntegrityError, match="not a PDF"):
        await reader.read_for_job(job_id=uuid.uuid4(), user_id=user_id, object_id=uuid.uuid4(), lease_token=uuid.uuid4())


@pytest.mark.asyncio
async def test_rejects_object_larger_than_worker_limit_before_download():
    user_id = uuid.uuid4()
    content = b"%PDF-1.7\nlarge"
    row = make_row(user_id, content, size=2048)
    s3 = FakeS3(content)
    reader = PrivateObjectReader(FakePool(FakeConnection(row)), make_settings(1024), s3)

    with pytest.raises(PrivateObjectIntegrityError, match="configured limit"):
        await reader.read_for_job(job_id=uuid.uuid4(), user_id=user_id, object_id=uuid.uuid4(), lease_token=uuid.uuid4())

    assert s3.calls == []


@pytest.mark.asyncio
async def test_rejects_object_key_outside_user_prefix_before_s3_access():
    user_id = uuid.uuid4()
    content = b"%PDF-1.7\\nprivate"
    row = make_row(user_id, content)
    row["object_key"] = "users/" + uuid.uuid4().hex + "/" + "a" * 32
    s3 = FakeS3(content)
    reader = PrivateObjectReader(FakePool(FakeConnection(row)), make_settings(), s3)

    with pytest.raises(PrivateObjectIntegrityError, match="tenant ownership"):
        await reader.read_for_job(job_id=uuid.uuid4(), user_id=user_id, object_id=uuid.uuid4(), lease_token=uuid.uuid4())

    assert s3.calls == []


@pytest.mark.asyncio
async def test_closes_s3_body_after_bounded_read():
    user_id = uuid.uuid4()
    content = b"%PDF-1.7\\nprivate"
    row = make_row(user_id, content)

    class TrackedBody:
        def __init__(self, value):
            self.stream = io.BytesIO(value)
            self.is_closed = False

        def read(self, size=-1):
            return self.stream.read(size)

        def close(self):
            self.is_closed = True
            self.stream.close()

    class TrackedS3(FakeS3):
        body = None

        def get_object(self, **kwargs):
            self.calls.append(kwargs)
            self.body = TrackedBody(self.content)
            return {"Body": self.body}

    s3 = TrackedS3(content)
    reader = PrivateObjectReader(FakePool(FakeConnection(row)), make_settings(), s3)

    await reader.read_for_job(job_id=uuid.uuid4(), user_id=user_id, object_id=uuid.uuid4(), lease_token=uuid.uuid4())

    assert s3.body.is_closed
