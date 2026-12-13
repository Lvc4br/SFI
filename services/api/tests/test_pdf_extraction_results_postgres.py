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


def _parser_output():
    return (
        '{"schema_version":1,"status":"review_required","page_count":1,'
        '"extracted_page_count":1,"text":"Example statement",'
        '"text_char_count":17,"truncated":false,"source_kind":"text_pdf"}'
    )


async def _create_active_job(session_factory, user_id, key):
    job_id = uuid.uuid4()
    object_id = uuid.uuid4()
    async with session_factory() as session:
        session.info["user_id"] = str(user_id)
        session.add(
            PrivateObject(
                id=object_id,
                user_id=user_id,
                object_key=f"users/{user_id.hex}/" + uuid.uuid4().hex,
                sha256="c" * 64,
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
                idempotency_key=key,
                request_hash="a" * 64,
                status="processing",
                attempts=1,
                max_attempts=5,
                locked_by="test-worker",
                locked_until=datetime.now(timezone.utc) + timedelta(minutes=5),
                lease_token=uuid.uuid4(),
            )
        )
        await session.commit()
    return job_id, object_id


async def _worker_insert_result(session_factory, user_id, job_id, object_id, result_id, output=None):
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
                "output": output or _parser_output(),
                "retention_until": datetime.now(timezone.utc) + timedelta(days=30),
            },
        )
        await session.commit()


def test_pdf_extraction_results_are_tenant_scoped(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        first = await _register(client, "pdf-results-first@example.com")
        second = await _register(client, "pdf-results-second@example.com")
        assert first.status_code == second.status_code == 201
        first_id = uuid.UUID(first.json()["user"]["id"])
        second_id = uuid.UUID(second.json()["user"]["id"])
        job_id, object_id = await _create_active_job(
            session_factory, first_id, "pdf-result-tenant-test"
        )
        result_id = uuid.uuid4()
        await _worker_insert_result(
            session_factory, first_id, job_id, object_id, result_id
        )

        async with session_factory() as session:
            session.info["user_id"] = str(first_id)
            own = await session.scalar(
                select(PdfExtractionResult).where(PdfExtractionResult.id == result_id)
            )
            assert own is not None
            assert own.review_status == "pending"

        async with session_factory() as session:
            session.info["user_id"] = str(second_id)
            foreign = await session.scalar(
                select(PdfExtractionResult).where(PdfExtractionResult.id == result_id)
            )
            assert foreign is None

    postgres_test_runner(scenario)


def test_worker_insert_requires_active_linked_job(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        registered = await _register(client, "pdf-results-worker@example.com")
        assert registered.status_code == 201
        user_id = uuid.UUID(registered.json()["user"]["id"])
        job_id, object_id = await _create_active_job(
            session_factory, user_id, "pdf-result-active-worker"
        )
        result_id = uuid.uuid4()
        await _worker_insert_result(
            session_factory, user_id, job_id, object_id, result_id
        )

        # A worker cannot persist a parser "success" state or arbitrary import outcome.
        invalid_job_id, invalid_object_id = await _create_active_job(
            session_factory, user_id, "pdf-result-invalid-output"
        )
        invalid_id = uuid.uuid4()
        with pytest.raises(Exception):
            await _worker_insert_result(
                session_factory,
                user_id,
                invalid_job_id,
                invalid_object_id,
                invalid_id,
                output='{"schema_version":1,"status":"success"}',
            )

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            persisted = await session.scalar(
                select(PdfExtractionResult).where(PdfExtractionResult.id == result_id)
            )
            assert persisted is not None
            assert persisted.review_status == "pending"

    postgres_test_runner(scenario)


def test_pdf_extraction_result_is_not_insertable_by_runtime(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        registered = await _register(client, "pdf-results-runtime@example.com")
        assert registered.status_code == 201
        user_id = uuid.UUID(registered.json()["user"]["id"])
        job_id, object_id = await _create_active_job(
            session_factory, user_id, "pdf-result-runtime-denied"
        )

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            session.add(
                PdfExtractionResult(
                    user_id=user_id,
                    job_id=job_id,
                    private_object_id=object_id,
                    parser_schema_version=1,
                    parser_output={
                        "schema_version": 1,
                        "status": "review_required",
                        "text": "",
                    },
                    retention_until=datetime.now(timezone.utc) + timedelta(days=30),
                )
            )
            with pytest.raises(Exception):
                await session.commit()
            await session.rollback()

    postgres_test_runner(scenario)
