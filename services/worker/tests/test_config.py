import pytest

from sfi_worker.config import WorkerSettings


def test_worker_settings_normalize_asyncpg_url(monkeypatch):
    monkeypatch.setenv("SFI_WORKER_DATABASE_URL", "postgresql+asyncpg://worker:secret@db/sfi?sslmode=require&channel_binding=require")
    monkeypatch.setenv("SFI_WORKER_ID", "worker-test-1")

    settings = WorkerSettings.from_env()

    assert settings.database_url == "postgresql://worker:secret@db/sfi?ssl=require"
    assert settings.worker_id.startswith("worker-test-1-")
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
