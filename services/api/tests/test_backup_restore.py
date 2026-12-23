import os
import stat

import pytest

from scripts.backup_restore import (
    SafetyError,
    _manifest_path,
    _read_and_verify_manifest,
    _validate_libpq_environment,
)


def _set_pgpass(path):
    path.write_text("*:*:*:*:fake\n", encoding="utf-8")
    if os.name == "posix":
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)


def test_staging_environment_requires_tls_and_pgpass(tmp_path, monkeypatch):
    pgpass = tmp_path / "pgpass"
    _set_pgpass(pgpass)
    values = {
        "SFI_BACKUP_ENVIRONMENT": "staging",
        "PGHOST": "staging-db.internal",
        "PGDATABASE": "sfi_staging",
        "PGUSER": "backup_user",
        "PGPASSFILE": str(pgpass),
        "PGSSLMODE": "require",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    assert _validate_libpq_environment()["PGDATABASE"] == "sfi_staging"


@pytest.mark.parametrize(
    ("name", "bad_value", "message"),
    [
        ("SFI_BACKUP_ENVIRONMENT", "production", "SFI_BACKUP_ENVIRONMENT"),
        ("PGSSLMODE", "prefer", "PGSSLMODE"),
        ("PGDATABASE", "sfi_prod", "produção"),
        ("PGPASSFILE", "", "PGPASSFILE"),
    ],
)
def test_backup_environment_fails_closed(tmp_path, monkeypatch, name, bad_value, message):
    pgpass = tmp_path / "pgpass"
    _set_pgpass(pgpass)
    values = {
        "SFI_BACKUP_ENVIRONMENT": "staging",
        "PGHOST": "staging-db.internal",
        "PGDATABASE": "sfi_staging",
        "PGUSER": "backup_user",
        "PGPASSFILE": str(pgpass),
        "PGSSLMODE": "require",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv(name, bad_value)
    with pytest.raises(SafetyError, match=message):
        _validate_libpq_environment()


def test_restore_requires_isolated_environment_and_database_prefix(tmp_path, monkeypatch):
    pgpass = tmp_path / "pgpass"
    _set_pgpass(pgpass)
    values = {
        "SFI_RESTORE_TARGET_ENVIRONMENT": "isolated",
        "PGHOST": "restore-db.internal",
        "PGDATABASE": "sfi_restore_test",
        "PGUSER": "restore_user",
        "PGPASSFILE": str(pgpass),
        "PGSSLMODE": "require",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    assert _validate_libpq_environment(restore=True)["PGDATABASE"] == "sfi_restore_test"
    monkeypatch.setenv("PGDATABASE", "sfi_staging")
    with pytest.raises(SafetyError, match="prefixo sfi_restore"):
        _validate_libpq_environment(restore=True)


def test_manifest_detects_modified_archive(tmp_path):
    import json

    archive = tmp_path / "backup.dump"
    archive.write_bytes(b"archive-data")
    _manifest_path(archive).write_text(
        json.dumps({"format": "pg_dump_custom", "size_bytes": archive.stat().st_size, "sha256": "0" * 64}),
        encoding="utf-8",
    )
    with pytest.raises(SafetyError, match="Integridade"):
        _read_and_verify_manifest(archive)
