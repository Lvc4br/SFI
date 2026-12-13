import uuid

import httpx

from sfi_api.models.private_object import PrivateObject
from sfi_api.models.worker_job import WorkerJob
from sfi_api.storage import StoredObject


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



def test_pdf_job_submission_is_idempotent_private_and_tenant_scoped(postgres_test_runner, monkeypatch):
    class FakeStorage:
        max_bytes = 1024 * 1024

        def __init__(self):
            self.put_calls = []
            self.delete_calls = []

        async def put(self, *, user_id, content, content_type):
            self.put_calls.append((user_id, content, content_type))
            return StoredObject(
                object_key=f"users/{user_id.hex}/" + "a" * 32,
                size_bytes=len(content),
                sha256=__import__("hashlib").sha256(content).hexdigest(),
                content_type="application/pdf",
            )

        async def delete(self, *, object_key, user_id):
            self.delete_calls.append((object_key, user_id))

    storage = FakeStorage()
    monkeypatch.setattr("sfi_api.routers.jobs.get_private_storage", lambda: storage)

    async def scenario(client: httpx.AsyncClient, session_factory):
        first = await client.post(
            "/api/v1/auth/register",
            json={"email": "jobs-upload-first@example.com", "password": "SenhaTeste123"},
        )
        second = await client.post(
            "/api/v1/auth/register",
            json={"email": "jobs-upload-second@example.com", "password": "SenhaTeste123"},
        )
        assert first.status_code == 201
        assert second.status_code == 201
        first_user_id = uuid.UUID(first.json()["user"]["id"])
        first_headers = {
            "Authorization": f"Bearer {first.json()['access_token']}",
            "Idempotency-Key": "statement-upload-001",
            "Content-Type": "application/pdf",
        }
        second_headers = {
            "Authorization": f"Bearer {second.json()['access_token']}",
        }
        pdf = b"%PDF-1.7\\nprivate bank statement"

        created = await client.post("/api/v1/jobs", content=pdf, headers=first_headers)
        assert created.status_code == 202
        created_body = created.json()
        assert created_body["status"] == "queued"
        assert "payload" not in created_body
        assert "object_key" not in created_body
        assert "idempotency_key" not in created_body

        duplicate = await client.post("/api/v1/jobs", content=pdf, headers=first_headers)
        assert duplicate.status_code == 200
        assert duplicate.json()["id"] == created_body["id"]
        assert len(storage.put_calls) == 1

        conflict = await client.post(
            "/api/v1/jobs",
            content=b"%PDF-1.7\\ndifferent document",
            headers=first_headers,
        )
        assert conflict.status_code == 409
        assert len(storage.put_calls) == 1

        other_user = await client.get(
            f"/api/v1/jobs/{created_body['id']}",
            headers=second_headers,
        )
        assert other_user.status_code == 404

        async with session_factory() as session:
            session.info["user_id"] = str(first_user_id)
            private_object = await session.scalar(
                __import__("sqlalchemy").select(PrivateObject).where(
                    PrivateObject.user_id == first_user_id
                )
            )
            assert private_object is not None
            assert private_object.content_type == "application/pdf"
            assert private_object.size_bytes == len(pdf)

    postgres_test_runner(scenario)
