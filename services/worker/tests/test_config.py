import pytest

from sfi_worker.config import WorkerSettings


def test_worker_settings_normalize_asyncpg_url(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql+asyncpg://worker:secret@db/sfi?sslmode=require&channel_binding=require")
    monkeypatch.setenv("SFI_WORKER_ID", "worker-test-1")

    settings = WorkerSettings.from_env()

    assert settings.database_url == "postgresql://worker:secret@db/sfi?ssl=require"
    assert settings.worker_id == "worker-test-1"
    assert len(settings.worker_id) <= 120
    assert settings.lease_seconds == 60


def test_worker_settings_require_database_url(monkeypatch):
    monkeypatch.delenv("SFI_WORKER_DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="SFI_WORKER_DATABASE_URL"):
        WorkerSettings.from_env()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SFI_WORKER_POLL_INTERVAL", "0.01"),
        ("SFI_WORKER_POLL_INTERVAL", "61"),
        ("SFI_WORKER_LEASE_SECONDS", "9"),
        ("SFI_WORKER_LEASE_SECONDS", "3601"),
        ("SFI_WORKER_POOL_MIN_SIZE", "0"),
        ("SFI_WORKER_POOL_MAX_SIZE", "21"),
    ],
)
def test_worker_settings_reject_out_of_range_values(monkeypatch, name, value):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError):
        WorkerSettings.from_env()


def test_worker_storage_settings_are_optional_until_storage_is_configured(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    settings = WorkerSettings.from_env()

    assert settings.storage_bucket is None
    assert settings.storage_max_file_bytes == 20 * 1024 * 1024


def test_worker_storage_settings_require_all_credentials(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    monkeypatch.setenv("SFI_STORAGE_BUCKET", "private-documents")
    monkeypatch.setenv("SFI_STORAGE_ENDPOINT_URL", "https://objects.example.test")

    with pytest.raises(ValueError, match="incompleta"):
        WorkerSettings.from_env()


def test_worker_rejects_http_storage_endpoint_in_production(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    monkeypatch.setenv("SFI_ENVIRONMENT", "production")
    monkeypatch.setenv("SFI_STORAGE_ENDPOINT_URL", "http://objects.example.test")
    monkeypatch.setenv("SFI_STORAGE_BUCKET", "private-documents")
    monkeypatch.setenv("SFI_STORAGE_ACCESS_KEY_ID", "access-key")
    monkeypatch.setenv("SFI_STORAGE_SECRET_ACCESS_KEY", "secret-key")

    with pytest.raises(ValueError, match="insegura"):
        WorkerSettings.from_env()


def test_worker_accepts_https_storage_endpoint_in_production(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    monkeypatch.setenv("SFI_ENVIRONMENT", "production")
    monkeypatch.setenv("SFI_STORAGE_ENDPOINT_URL", "https://objects.example.test")
    monkeypatch.setenv("SFI_STORAGE_BUCKET", "private-documents")
    monkeypatch.setenv("SFI_STORAGE_ACCESS_KEY_ID", "access-key")
    monkeypatch.setenv("SFI_STORAGE_SECRET_ACCESS_KEY", "secret-key")

    settings = WorkerSettings.from_env()

    assert settings.storage_endpoint_url == "https://objects.example.test"
    assert settings.storage_bucket == "private-documents"



def test_pdf_sandbox_settings_are_optional_and_bounded(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    settings = WorkerSettings.from_env()
    assert settings.pdf_sandbox_endpoint_url is None
    assert settings.pdf_sandbox_bearer_token is None
    assert settings.pdf_sandbox_timeout_seconds == 35


def test_pdf_sandbox_requires_endpoint_and_token_together(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    monkeypatch.setenv("SFI_PDF_SANDBOX_ENDPOINT_URL", "https://sandbox.example.test")

    with pytest.raises(ValueError, match="incompleta"):
        WorkerSettings.from_env()


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://sandbox.example.test",
        "https://user:pass@sandbox.example.test",
        "https://sandbox.example.test?token=secret",
    ],
)
def test_pdf_sandbox_rejects_insecure_endpoint(monkeypatch, endpoint):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql://worker:secret@db/sfi")
    monkeypatch.setenv("SFI_PDF_SANDBOX_ENDPOINT_URL", endpoint)
    monkeypatch.setenv("SFI_PDF_SANDBOX_BEARER_TOKEN", "sandbox-secret")

    with pytest.raises(ValueError):
        WorkerSettings.from_env()
