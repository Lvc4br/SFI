import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from sfi_worker.config import WorkerSettings
from sfi_worker.errors import PermanentJobError
from sfi_worker.pdf_extraction import build_pdf_extraction_handler
from sfi_worker.pdf_sandbox import PdfParseResult
from sfi_worker.private_objects import PrivateObjectContent
from sfi_worker.queue import ClaimedJob


class FakeConnection:
    def __init__(self):
        self.query = None
        self.args = None

    async def fetchval(self, query, *args):
        self.query = query
        self.args = args
        return args[0]


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, *_args):
        return None


class FakePool:
    def __init__(self):
        self.connection = FakeConnection()

    def acquire(self):
        return FakeAcquire(self.connection)


class FakeReader:
    def __init__(self, *_args):
        pass

    async def read_for_job(self, *, job_id, user_id, object_id, lease_token):
        return PrivateObjectContent(
            object_id=object_id,
            content=b"%PDF-1.7\nfixture",
            sha256="a" * 64,
            size_bytes=16,
        )


class FakeSandbox:
    result = PdfParseResult(
        status="review_required",
        page_count=1,
        extracted_page_count=1,
        text="Extrato para revisão",
        text_char_count=len("Extrato para revisão"),
        truncated=False,
        source_kind="text_pdf",
    )

    def __init__(self, **_kwargs):
        pass

    async def parse(self, **_kwargs):
        return self.result


def make_settings():
    return WorkerSettings(
        database_url="postgresql://worker:secret@localhost/sfi",
        worker_id="worker-test",
        storage_endpoint_url="https://storage.example.invalid",
        storage_bucket="private-documents",
        storage_access_key_id="access",
        storage_secret_access_key="secret",
        pdf_sandbox_endpoint_url="https://sandbox.example.invalid",
        pdf_sandbox_bearer_token="t" * 48,
    )


def make_job():
    object_id = uuid.uuid4()
    return ClaimedJob(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        task_type="bank_statement.pdf.extract.v1",
        payload={"private_object_id": str(object_id)},
        attempts=1,
        max_attempts=5,
        locked_until=datetime.now(UTC) + timedelta(minutes=1),
        lease_token=uuid.uuid4(),
    )


@pytest.mark.asyncio
async def test_pdf_handler_persists_review_only_result_with_current_lease(monkeypatch):
    import sfi_worker.pdf_extraction as module

    monkeypatch.setattr(module, "PrivateObjectReader", FakeReader)
    monkeypatch.setattr(module, "PdfSandboxClient", FakeSandbox)
    pool = FakePool()
    job = make_job()

    handler = build_pdf_extraction_handler(pool, make_settings())
    await handler(job)

    assert "job.lease_token = $11" in pool.connection.query
    assert "ON CONFLICT (job_id) DO NOTHING" in pool.connection.query
    assert pool.connection.args[1] == job.id
    assert pool.connection.args[2] == job.user_id
    assert pool.connection.args[3] == uuid.UUID(job.payload["private_object_id"])
    assert pool.connection.args[10] == job.lease_token
    metadata = json.loads(pool.connection.args[9])
    assert metadata["truncated"] is False
    assert metadata["source_kind"] == "text_pdf"


@pytest.mark.asyncio
async def test_pdf_handler_marks_parser_rejection_as_permanent(monkeypatch):
    import sfi_worker.pdf_extraction as module

    class RejectingSandbox(FakeSandbox):
        async def parse(self, **_kwargs):
            return PdfParseResult(status="rejected", error_code="encrypted_pdf_unsupported")

    monkeypatch.setattr(module, "PrivateObjectReader", FakeReader)
    monkeypatch.setattr(module, "PdfSandboxClient", RejectingSandbox)
    pool = FakePool()
    handler = build_pdf_extraction_handler(pool, make_settings())

    with pytest.raises(PermanentJobError, match="encrypted_pdf_unsupported"):
        await handler(make_job())

    assert pool.connection.query is None
