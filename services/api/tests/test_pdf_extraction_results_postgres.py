import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, text

from sfi_api.models.pdf_extraction_result import PdfExtractionResult
from sfi_api.models.private_object import PrivateObject
from sfi_api.models.worker_job import WorkerJob


def _register(client, email):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )


def test_pdf_extraction_results_are_tenant_scoped_and_not_publicly_mutable(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        first = await _register(client, "pdf-results-first@example.com")
        second = await _register(client, "pdf-results-second@example.com")
        assert first.status_code == second.status_code == 201
        first_id = uuid.UUID(first.json()["user"]["id"])
        second_token = second.json()["access_token"]
        job_id = uuid.uuid4()
        object_id = uuid.uuid4()
        result_id = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(first_id)
            session.add(
                PrivateObject(
                    id=object_id,
                    user_id=first_id,
                    object_key=f"users/{first_id.hex}/" + "c" * 32,
                    sha256="c" * 64,
                    size_bytes=256,
                    content_type="application/pdf",
                )
            )
            session.add(
                WorkerJob(
                    id=job_id,
                    user_id=first_id,
                    task_type="bank_statement.pdf.extract.v1",
                    payload={"private_object_id": str(object_id)},
                    idempotency_key="pdf-result-tenant-test",
                    request_hash="a" * 64,
                )
            )
            session.add(
                PdfExtractionResult(
                    id=result_id,
                    user_id=first_id,
                    job_id=job_id,
                    private_object_id=object_id,
                    parser_schema_version=1,
                    parser_output={
                        "schema_version": 1,
                        "status": "review_required",
                        "page_count": 1,
                        "extracted_page_count": 1,
                        "text": "Example statement",
                        "text_char_count": 17,
                        "truncated": False,
                        "source_kind": "text_pdf",
                    },
                    retention_until=datetime.now(timezone.utc) + timedelta(days=30),
                )
            )
            await session.commit()

        async with session_factory() as session:
            session.info["user_id"] = str(first_id)
            own = await session.scalar(
                select(PdfExtractionResult).where(PdfExtractionResult.id == result_id)
            )
            assert own is not None
            assert own.review_status == "pending"

        async with session_factory() as session:
            session.info["user_id"] = str(uuid.uuid4())
            foreign = await session.scalar(
                select(PdfExtractionResult).where(PdfExtractionResult.id == result_id)
            )
            assert foreign is None

        response = await client.get(
            f"/api/v1/jobs/{job_id}",
            headers={"Authorization": f"Bearer {second_token}"},
        )
        assert response.status_code == 404

    postgres_test_runner(scenario)


def test_worker_can_insert_result_only_for_active_linked_job(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        registered = await _register(client, "pdf-results-worker@example.com")
        assert registered.status_code == 201
        user_id = uuid.UUID(registered.json()["user"]["id"])
        job_id = uuid.uuid4()
        object_id = uuid.uuid4()
        result_id = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            session.add(
                PrivateObject(
                    id=object_id,
                    user_id=user_id,
                    object_key=f"users/{user_id.hex}/" + "d" * 32,
                    sha256="d" * 64,
                    size_bytes=256,
                    content_type="application/pdf",
                )
            )
            session.add(
                WorkerJob(
                    id=job_id,
                    user_id=user_id,
                    task_type="bank_statement.pdf.extract.v1",
                    payload={"private_object_id": str(object_id)},
                    idempotency_key="pdf-result-active-worker",
                    request_hash="b" * 64,
                    status="processing",
                    attempts=1,
                    max_attempts=5,
                    locked_by="test-worker",
                    locked_until=datetime.now(timezone.utc) + timedelta(minutes=5),
                    lease_token=uuid.uuid4(),
                )
            )
            await session.commit()

        async with session_factory() as session:
            await session.execute(text('SET LOCAL ROLE "sfi_worker"'))
            await session.execute(
                text(
                    """
                    INSERT INTO pdf_extraction_results (
                        id, user_id, job_id, private_object_id,
                        parser_schema_version, parser_output, review_status, retention_until
                    ) VALUES (
                        :id, :user_id, :job_id, :object_id,
                        1, CAST(:output AS jsonb), 'pending', :retention_until
                    )
                    """
                ),
                {
                    "id": result_id,
                    "user_id": user_id,
                    "job_id": job_id,
                    "object_id": object_id,
                    "output": '{"schema_version":1,"status":"review_required","page_count":1,"extracted_page_count":1,"text":"","text_char_count":0,"truncated":false,"source_kind":"text_pdf"}',
                    "retention_until": datetime.now(timezone.utc) + timedelta(days=30),
                },
            )
            await session.commit()

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            persisted = await session.scalar(
                select(PdfExtractionResult).where(PdfExtractionResult.id == result_id)
            )
            assert persisted is not None
            assert persisted.review_status == "pending"

    postgres_test_runner(scenario)


def test_pdf_extraction_result_rejects_non_review_state(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        registered = await _register(client, "pdf-results-state@example.com")
        assert registered.status_code == 201
        user_id = uuid.UUID(registered.json()["user"]["id"])
        job_id = uuid.uuid4()
        object_id = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            session.add(
                PrivateObject(
                    id=object_id,
                    user_id=user_id,
                    object_key=f"users/{user_id.hex}/" + "e" * 32,
                    sha256="e" * 64,
                    size_bytes=256,
                    content_type="application/pdf",
                )
            )
            session.add(
                WorkerJob(
                    id=job_id,
                    user_id=user_id,
                    task_type="bank_statement.pdf.extract.v1",
                    payload={"private_object_id": str(object_id)},
                    idempotency_key="pdf-result-invalid-state",
                    request_hash="c" * 64,
                )
            )
            session.add(
                PdfExtractionResult(
                    user_id=user_id,
                    job_id=job_id,
                    private_object_id=object_id,
                    parser_schema_version=1,
                    parser_output={"status": "success"},
                    review_status="pending",
                    retention_until=datetime.now(timezone.utc) + timedelta(days=30),
                )
            )
            with pytest.raises(Exception):
                await session.commit()
            await session.rollback()

    postgres_test_runner(scenario)
