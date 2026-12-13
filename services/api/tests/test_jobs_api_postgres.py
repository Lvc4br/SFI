import uuid

import httpx
from sqlalchemy import select

from sfi_api.models.private_object import PrivateObject
from sfi_api.models.worker_job import WorkerJob


def test_job_status_is_tenant_scoped_and_redacts_internal_payload(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        first = await client.post(
            "/api/v1/auth/register",
            json={"email": "jobs-api-first@example.com", "password": "SenhaTeste123"},
        )
        second = await client.post(
            "/api/v1/auth/register",
            json={"email": "jobs-api-second@example.com", "password": "SenhaTeste123"},
        )
        assert first.status_code == 201
        assert second.status_code == 201

        first_user_id = uuid.UUID(first.json()["user"]["id"])
        job_id = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(first_user_id)
            session.add(
                WorkerJob(
                    id=job_id,
                    user_id=first_user_id,
                    task_type="bank_statement.pdf.extract.v1",
                    payload={"object_key": "private/opaque/secret-object", "document_name": "statement.pdf"},
                    idempotency_key="jobs-api-redaction",
                    request_hash="c" * 64,
                )
            )
            await session.commit()

        first_headers = {"Authorization": f"Bearer {first.json()['access_token']}"}
        second_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}

        own_response = await client.get(f"/api/v1/jobs/{job_id}", headers=first_headers)
        assert own_response.status_code == 200
        body = own_response.json()
        assert body["id"] == str(job_id)
        assert body["task_type"] == "bank_statement.pdf.extract.v1"
        assert "payload" not in body
        assert "object_key" not in body
        assert "request_hash" not in body
        assert "idempotency_key" not in body
        assert "lease_token" not in body

        other_response = await client.get(f"/api/v1/jobs/{job_id}", headers=second_headers)
        assert other_response.status_code == 404
        assert other_response.json()["detail"] == "Tarefa não encontrada."

        second_list = await client.get("/api/v1/jobs", headers=second_headers)
        assert second_list.status_code == 200
        assert second_list.json() == []

    postgres_test_runner(scenario)


def test_private_object_metadata_is_enforced_by_tenant_rls(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        first = await client.post(
            "/api/v1/auth/register",
            json={"email": "private-object-first@example.com", "password": "SenhaTeste123"},
        )
        second = await client.post(
            "/api/v1/auth/register",
            json={"email": "private-object-second@example.com", "password": "SenhaTeste123"},
        )
        assert first.status_code == 201
        assert second.status_code == 201
        first_id = uuid.UUID(first.json()["user"]["id"])
        second_id = uuid.UUID(second.json()["user"]["id"])
        object_id = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(first_id)
            session.add(
                PrivateObject(
                    id=object_id,
                    user_id=first_id,
                    object_key=f"users/{first_id.hex}/" + "a" * 32,
                    sha256="d" * 64,
                    size_bytes=128,
                    content_type="application/pdf",
                )
            )
            await session.commit()

        async with session_factory() as session:
            session.info["user_id"] = str(first_id)
            own_object = await session.scalar(
                select(PrivateObject).where(PrivateObject.id == object_id)
            )
            assert own_object is not None

        async with session_factory() as session:
            session.info["user_id"] = str(second_id)
            foreign_object = await session.scalar(
                select(PrivateObject).where(PrivateObject.id == object_id)
            )
            assert foreign_object is None

    postgres_test_runner(scenario)
