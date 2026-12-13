import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import text

from sfi_api.models.private_object import PrivateObject
from sfi_api.models.worker_job import WorkerJob


def test_pdf_result_read_is_authenticated_and_tenant_scoped(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        first = await client.post(
            "/api/v1/auth/register",
            json={"email": "pdf-result-api-first@example.com", "password": "SenhaTeste123"},
        )
        second = await client.post(
            "/api/v1/auth/register",
            json={"email": "pdf-result-api-second@example.com", "password": "SenhaTeste123"},
        )
        assert first.status_code == second.status_code == 201
        user_id = uuid.UUID(first.json()["user"]["id"])
        other_token = second.json()["access_token"]
        job_id = uuid.uuid4()
        object_id = uuid.uuid4()
        result_id = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            session.add(
                PrivateObject(
                    id=object_id,
                    user_id=user_id,
                    object_key=f"users/{user_id.hex}/" + uuid.uuid4().hex,
                    sha256="f" * 64,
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
                    idempotency_key="pdf-result-api-read",
                    request_hash="f" * 64,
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
                    "output": (
                        '{"schema_version":1,"status":"review_required","page_count":1,'
                        '"extracted_page_count":1,"text":"Example statement",'
                        '"text_char_count":17,"truncated":false,"source_kind":"text_pdf"}'
                    ),
                    "retention_until": datetime.now(timezone.utc) + timedelta(days=30),
                },
            )
            await session.commit()

        own = await client.get(
            f"/api/v1/jobs/{job_id}/pdf-result",
            headers={"Authorization": f"Bearer {first.json()['access_token']}"},
        )
        assert own.status_code == 200
        body = own.json()
        assert body["id"] == str(result_id)
        assert body["review_status"] == "pending"
        assert body["parser_output"]["status"] == "review_required"
        assert body["parser_output"]["text"] == "Example statement"
        assert "private_object_id" not in body
        assert "user_id" not in body

        foreign = await client.get(
            f"/api/v1/jobs/{job_id}/pdf-result",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert foreign.status_code == 404

        anonymous = await client.get(f"/api/v1/jobs/{job_id}/pdf-result")
        assert anonymous.status_code == 401

    postgres_test_runner(scenario)
