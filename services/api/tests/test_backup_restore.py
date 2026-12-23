import os
import stat
from pathlib import Path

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



def test_restore_uses_single_transaction_for_atomicity(tmp_path, monkeypatch):
    from scripts import backup_restore

    pgpass = tmp_path / "pgpass"
    _set_pgpass(pgpass)
    for key, value in {
        "SFI_RESTORE_TARGET_ENVIRONMENT": "isolated",
        "PGHOST": "restore-db.internal",
        "PGDATABASE": "sfi_restore_atomic",
        "PGUSER": "restore_user",
        "PGPASSFILE": str(pgpass),
        "PGSSLMODE": "require",
    }.items():
        monkeypatch.setenv(key, value)

    archive = tmp_path / "backup.dump"
    archive.write_bytes(b"archive")
    monkeypatch.setattr(backup_restore, "_read_and_verify_manifest", lambda _: {"sha256": "abc"})
    commands = []

    def fake_run(command, *, env):
        commands.append(list(command))
        if command[0] == "psql":
            return "0"
        return ""

    monkeypatch.setattr(backup_restore, "_run", fake_run)
    result = backup_restore.restore(archive, confirm_isolated_target=True)

    restore_command = next(command for command in commands if command[0] == "pg_restore" and "--dbname" in command)
    assert "--single-transaction" in restore_command
    assert result["restored"] is True


def test_restore_refuses_nonempty_database_before_restore(tmp_path, monkeypatch):
    from scripts import backup_restore

    pgpass = tmp_path / "pgpass"
    _set_pgpass(pgpass)
    for key, value in {
        "SFI_RESTORE_TARGET_ENVIRONMENT": "isolated",
        "PGHOST": "restore-db.internal",
        "PGDATABASE": "sfi_restore_nonempty",
        "PGUSER": "restore_user",
        "PGPASSFILE": str(pgpass),
        "PGSSLMODE": "require",
    }.items():
        monkeypatch.setenv(key, value)

    archive = tmp_path / "backup.dump"
    archive.write_bytes(b"archive")
    monkeypatch.setattr(backup_restore, "_read_and_verify_manifest", lambda _: {"sha256": "abc"})
    commands = []

    def fake_run(command, *, env):
        commands.append(list(command))
        if command[0] == "psql":
            return "3"
        return ""

    monkeypatch.setattr(backup_restore, "_run", fake_run)
    with pytest.raises(SafetyError, match="não está vazio"):
        backup_restore.restore(archive, confirm_isolated_target=True)

    assert not any(command[0] == "pg_restore" and "--dbname" in command for command in commands)



def test_backup_cleans_archive_when_manifest_publish_fails(tmp_path, monkeypatch):
    from scripts import backup_restore

    archive = tmp_path / "backup.dump"
    monkeypatch.setattr(backup_restore, "_validate_libpq_environment", lambda: {"PGDATABASE": "sfi_staging"})
    real_replace = backup_restore.os.replace
    replace_calls = 0

    def fake_run(command, *, env):
        Path(command[command.index("--file") + 1]).write_bytes(b"valid-dump")
        return ""

    def fail_manifest_replace(source, destination):
        nonlocal replace_calls
        replace_calls += 1
        if replace_calls == 2:
            raise OSError("simulated manifest publication failure")
        return real_replace(source, destination)

    monkeypatch.setattr(backup_restore, "_run", fake_run)
    monkeypatch.setattr(backup_restore.os, "replace", fail_manifest_replace)

    with pytest.raises(SafetyError, match="manifesto; backup incompleto removido"):
        backup_restore.backup(archive)

    assert not archive.exists()
    assert not _manifest_path(archive).exists()
    assert not list(tmp_path.glob("*.tmp"))
    assert not list(tmp_path.glob(".*.tmp"))


def test_backup_cleans_temporary_archive_when_dump_fails(tmp_path, monkeypatch):
    from scripts import backup_restore

    archive = tmp_path / "backup.dump"
    monkeypatch.setattr(backup_restore, "_validate_libpq_environment", lambda: {"PGDATABASE": "sfi_staging"})

    def fail_dump(command, *, env):
        raise SafetyError("simulated pg_dump failure")

    monkeypatch.setattr(backup_restore, "_run", fail_dump)

    with pytest.raises(SafetyError, match="pg_dump failure"):
        backup_restore.backup(archive)

    assert not archive.exists()
    assert not _manifest_path(archive).exists()
    assert not list(tmp_path.glob("*.tmp"))
    assert not list(tmp_path.glob(".*.tmp"))


def test_validate_restored_database_checks_schema_rls_and_card_reversal_guards(monkeypatch):
    from scripts import backup_restore

    monkeypatch.setattr(
        backup_restore, "_validate_libpq_environment",
        lambda *, restore=False: {"PGDATABASE": "sfi_restore_validation"},
    )
    commands = []

    def fake_run(command, *, env):
        commands.append(list(command))
        return "t"

    monkeypatch.setattr(backup_restore, "_run", fake_run)
    result = backup_restore.validate_restored_database()

    query = commands[0][commands[0].index("--command") + 1]
    assert "0042_card_purchase_rev_integrity" in query
    assert "relforcerowsecurity" in query
    assert "sfi_user_isolation" in query
    assert "pg_get_expr(p.polqual, p.polrelid)" in query
    assert "pg_get_expr(p.polwithcheck, p.polrelid)" in query
    assert "credit_card_purchase_reversal_allocations" in query
    assert "credit_card_purchase_reversals" in query
    assert "t.tgenabled <> 'D'" in query
    assert "con.condeferrable AND con.condeferred" in query
    assert result["validated"] is True
    assert result["tenant_rls_tables_checked"] == 12


def test_validate_restored_database_fails_closed_on_missing_guards(monkeypatch):
    from scripts import backup_restore

    monkeypatch.setattr(
        backup_restore, "_validate_libpq_environment",
        lambda *, restore=False: {"PGDATABASE": "sfi_restore_validation"},
    )
    monkeypatch.setattr(backup_restore, "_run", lambda command, *, env: "f")

    with pytest.raises(SafetyError, match="Validação pós-restore falhou"):
        backup_restore.validate_restored_database()
