import uuid

from fastapi.testclient import TestClient

from sfi_api.config import Settings


class FakeS3:
    def __init__(self):
        self.put_calls = []
        self.deleted = []

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)

    def delete_object(self, **kwargs):
        self.deleted.append(kwargs)


def configure_storage(monkeypatch):
    import sfi_api.routers.jobs as jobs_router

    settings = Settings(
        pdf_import_enabled=True,
        storage_endpoint_url="https://storage.example.invalid",
        storage_bucket="sfi-private",
        storage_access_key_id="test-access",
        storage_secret_access_key="test-secret",
    )
    storage = FakeS3()
    monkeypatch.setattr(jobs_router, "get_settings", lambda: settings)
    monkeypatch.setattr(jobs_router.boto3, "client", lambda *_args, **_kwargs: storage)
    return storage


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def upload(test_client, headers, content, key):
    return test_client.post(
        "/api/v1/jobs/pdf-extractions",
        headers={
            **headers,
            "Content-Type": "application/pdf",
            "Idempotency-Key": key,
        },
        content=content,
    )


def test_pdf_upload_is_private_and_creates_queued_job(test_client, monkeypatch):
    storage = configure_storage(monkeypatch)
    headers = register(test_client, "pdf-upload@example.com")
    content = b"%PDF-1.7\nprivate bank statement"

    response = upload(test_client, headers, content, "pdf-upload-001")

    assert response.status_code == 202
    payload = response.json()
    assert payload["task_type"] == "bank_statement.pdf.extract.v1"
    assert payload["status"] == "queued"
    assert uuid.UUID(payload["id"])
    assert len(storage.put_calls) == 1
    stored = storage.put_calls[0]
    assert stored["Bucket"] == "sfi-private"
    assert stored["Key"].startswith("users/")
    assert stored["ContentType"] == "application/pdf"
    assert stored["ServerSideEncryption"] == "AES256"
    assert "ACL" not in stored


def test_pdf_upload_idempotency_returns_existing_job_without_second_upload(
    test_client,
    monkeypatch,
):
    storage = configure_storage(monkeypatch)
    headers = register(test_client, "pdf-idempotent@example.com")
    content = b"%PDF-1.7\nstatement"

    first = upload(test_client, headers, content, "same-pdf-key")
    second = upload(test_client, headers, content, "same-pdf-key")

    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(storage.put_calls) == 1


def test_pdf_upload_rejects_reused_idempotency_key_with_different_file(
    test_client,
    monkeypatch,
):
    storage = configure_storage(monkeypatch)
    headers = register(test_client, "pdf-idempotency-conflict@example.com")

    first = upload(test_client, headers, b"%PDF-1.7\nfirst", "conflict-key")
    second = upload(test_client, headers, b"%PDF-1.7\nsecond", "conflict-key")

    assert first.status_code == 202
    assert second.status_code == 409
    assert len(storage.put_calls) == 1


def test_pdf_upload_rejects_invalid_signature(test_client, monkeypatch):
    configure_storage(monkeypatch)
    headers = register(test_client, "pdf-invalid-signature@example.com")

    response = upload(test_client, headers, b"not a PDF", "invalid-pdf")

    assert response.status_code == 415


def test_pdf_upload_rejects_files_over_two_mib(test_client, monkeypatch):
    configure_storage(monkeypatch)
    headers = register(test_client, "pdf-oversized@example.com")

    response = upload(
        test_client,
        headers,
        b"%PDF-1.7\n" + b"x" * (2 * 1024 * 1024),
        "oversized-pdf",
    )

    assert response.status_code == 413


def test_pdf_upload_requires_explicit_backend_feature_flag(test_client, monkeypatch):
    import sfi_api.routers.jobs as jobs_router

    settings = Settings(
        storage_endpoint_url="https://storage.example.invalid",
        storage_bucket="sfi-private",
        storage_access_key_id="test-access",
        storage_secret_access_key="test-secret",
    )
    monkeypatch.setattr(jobs_router, "get_settings", lambda: settings)
    headers = register(test_client, "pdf-disabled@example.com")

    response = upload(
        test_client,
        headers,
        b"%PDF-1.7\\ndisabled",
        "pdf-disabled",
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Importação PDF desabilitada neste ambiente."
