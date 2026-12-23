#!/usr/bin/env python3
"""Fail-closed PostgreSQL backup and restore helpers for isolated SFI staging."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path


class SafetyError(RuntimeError):
    pass


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SafetyError(f"Variável obrigatória ausente: {name}")
    return value


def _assert_no_production_markers(*values: str) -> None:
    if any(marker in value.casefold() for value in values for marker in ("prod", "production", "live")):
        raise SafetyError("Origem/destino contém marcador de produção; operação bloqueada.")


def _validate_libpq_environment(*, restore: bool = False) -> dict[str, str]:
    attestation = "SFI_RESTORE_TARGET_ENVIRONMENT" if restore else "SFI_BACKUP_ENVIRONMENT"
    expected = "isolated" if restore else "staging"
    if _required_env(attestation).casefold() != expected:
        raise SafetyError(f"{attestation} deve ser {expected!r}.")
    host = _required_env("PGHOST")
    database = _required_env("PGDATABASE")
    user = _required_env("PGUSER")
    password_file = Path(_required_env("PGPASSFILE")).expanduser()
    if os.environ.get("PGSSLMODE", "").casefold() != "require":
        raise SafetyError("PGSSLMODE deve ser require.")
    if not password_file.is_file():
        raise SafetyError("PGPASSFILE deve apontar para um arquivo existente.")
    if os.name == "posix" and stat.S_IMODE(password_file.stat().st_mode) & 0o077:
        raise SafetyError("PGPASSFILE deve ter permissões restritas (chmod 600).")
    _assert_no_production_markers(host, database)
    if restore and not re.fullmatch(r"sfi_restore_[a-z0-9_]{1,40}", database):
        raise SafetyError("Banco de restauração deve usar o prefixo sfi_restore_.")
    env = os.environ.copy()
    env.update({
        "PGHOST": host, "PGDATABASE": database, "PGUSER": user,
        "PGPASSFILE": str(password_file), "PGSSLMODE": "require",
        "PGCONNECT_TIMEOUT": os.environ.get("PGCONNECT_TIMEOUT", "10"),
    })
    return env


def _run(command: Sequence[str], *, env: dict[str, str]) -> str:
    try:
        result = subprocess.run(list(command), check=True, capture_output=True, text=True, env=env)
    except FileNotFoundError as exc:
        raise SafetyError(f"Executável obrigatório não encontrado: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise SafetyError(f"Comando {command[0]} falhou (código {exc.returncode}); saída omitida por segurança.") from exc
    return result.stdout.strip()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_path(archive: Path) -> Path:
    return archive.with_name(archive.name + ".manifest.json")


def _read_and_verify_manifest(archive: Path) -> dict[str, object]:
    manifest_path = _manifest_path(archive)
    if not archive.is_file() or not manifest_path.is_file():
        raise SafetyError("Arquivo de backup ou manifesto ausente.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SafetyError("Manifesto inválido ou ilegível.") from exc
    if manifest.get("format") != "pg_dump_custom":
        raise SafetyError("Formato de backup não reconhecido.")
    if manifest.get("size_bytes") != archive.stat().st_size or manifest.get("sha256") != _sha256(archive):
        raise SafetyError("Integridade do backup diverge do manifesto.")
    return manifest


def backup(archive: Path) -> dict[str, object]:
    env = _validate_libpq_environment()
    manifest_path = _manifest_path(archive)
    if archive.exists() or manifest_path.exists():
        raise SafetyError("Destino já existe; sobrescrita é bloqueada.")
    archive.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{archive.name}.", suffix=".tmp", dir=archive.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        _run(["pg_dump", "--no-password", "--format=custom", "--no-owner", "--no-acl", "--file", str(temporary)], env=env)
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise SafetyError("pg_dump não produziu um arquivo válido.")
        manifest: dict[str, object] = {
            "format": "pg_dump_custom",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_environment": "staging",
            "source_database": env["PGDATABASE"],
            "size_bytes": temporary.stat().st_size,
            "sha256": _sha256(temporary),
        }
        manifest_fd, manifest_tmp_name = tempfile.mkstemp(
            prefix=f".{manifest_path.name}.", suffix=".tmp", dir=manifest_path.parent,
        )
        manifest_tmp = Path(manifest_tmp_name)
        try:
            with os.fdopen(manifest_fd, "w", encoding="utf-8") as manifest_file:
                manifest_file.write(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
            os.replace(temporary, archive)
            try:
                os.replace(manifest_tmp, manifest_path)
            except OSError as exc:
                archive.unlink(missing_ok=True)
                raise SafetyError("Falha ao publicar manifesto; backup incompleto removido.") from exc
        finally:
            manifest_tmp.unlink(missing_ok=True)
        return manifest
    finally:
        temporary.unlink(missing_ok=True)


def verify(archive: Path) -> dict[str, object]:
    manifest = _read_and_verify_manifest(archive)
    _run(["pg_restore", "--list", str(archive)], env=os.environ.copy())
    return manifest


def restore(archive: Path, *, confirm_isolated_target: bool) -> dict[str, object]:
    if not confirm_isolated_target:
        raise SafetyError("Restauração exige --confirm-isolated-target.")
    manifest = _read_and_verify_manifest(archive)
    _run(["pg_restore", "--list", str(archive)], env=os.environ.copy())
    env = _validate_libpq_environment(restore=True)
    count = _run([
        "psql", "--no-password", "--no-psqlrc", "--tuples-only", "--no-align",
        "--set", "ON_ERROR_STOP=1",
        "--command",
        "SELECT "
        "(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema') + "
        "(SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
        "WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema') + "
        "(SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace "
        "WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema') + "
        "(SELECT count(*) FROM pg_namespace WHERE nspname !~ '^pg_' "
        "AND nspname NOT IN ('information_schema','public'))",
    ], env=env)
    if count.strip() != "0":
        raise SafetyError("Banco de destino não está vazio; restauração bloqueada.")
    _run([
        "pg_restore", "--no-password", "--exit-on-error", "--single-transaction", "--no-owner", "--no-acl",
        "--dbname", env["PGDATABASE"], str(archive),
    ], env=env)
    return {
        "restored": True,
        "target_database": env["PGDATABASE"],
        "archive_sha256": manifest["sha256"],
        "note": "Restore sem DROP/CLEAN; validação funcional posterior obrigatória.",
    }


def validate_restored_database() -> dict[str, object]:
    """Validate schema revision and tenant-RLS protections after an isolated restore."""
    env = _validate_libpq_environment(restore=True)
    tenant_tables = [
        "users", "accounts", "categories", "transactions", "transfers", "budgets",
        "recurrences", "revoked_access_tokens", "refresh_tokens", "shopping_lists",
        "shopping_list_items", "transfer_reversals",
    ]
    table_values = ", ".join(f"'{name}'" for name in tenant_tables)
    query = (
        "SELECT "
        "COALESCE((SELECT version_num = '0042_card_purchase_rev_integrity' "
        "FROM alembic_version LIMIT 1), false) "
        "AND NOT EXISTS ("
        "SELECT expected.table_name "
        f"FROM unnest(ARRAY[{table_values}]) AS expected(table_name) "
        "LEFT JOIN pg_class c ON c.relname = expected.table_name "
        "AND c.relnamespace = current_schema()::regnamespace "
        "LEFT JOIN pg_policy p ON p.polrelid = c.oid "
        "AND p.polname = 'sfi_user_isolation' "
        "WHERE c.oid IS NULL OR NOT c.relrowsecurity "
        "OR NOT c.relforcerowsecurity OR p.oid IS NULL "
        "OR pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%app.user_id%' "
        "OR pg_get_expr(p.polwithcheck, p.polrelid) NOT LIKE '%app.user_id%'"
        ") "
        "AND to_regprocedure('sfi_validate_card_purchase_reversal_allocation()') IS NOT NULL "
        "AND to_regprocedure('sfi_validate_card_purchase_reversal_complete()') IS NOT NULL "
        "AND EXISTS (SELECT 1 FROM pg_trigger t "
        "JOIN pg_class c ON c.oid = t.tgrelid "
        "WHERE t.tgname = 'trg_cc_purchase_reversal_allocation_valid' "
        "AND c.relname = 'credit_card_purchase_reversal_allocations' "
        "AND t.tgenabled <> 'D' AND NOT t.tgisinternal) "
        "AND EXISTS (SELECT 1 FROM pg_trigger t "
        "JOIN pg_class c ON c.oid = t.tgrelid "
        "JOIN pg_constraint con ON con.oid = t.tgconstraint "
        "WHERE t.tgname = 'trg_cc_purchase_reversal_complete' "
        "AND c.relname = 'credit_card_purchase_reversals' "
        "AND t.tgenabled <> 'D' AND NOT t.tgisinternal "
        "AND con.contype = 't' AND con.condeferrable AND con.condeferred)"
    )
    result = _run([
        "psql", "--no-password", "--no-psqlrc", "--tuples-only", "--no-align",
        "--set", "ON_ERROR_STOP=1", "--command", query,
    ], env=env)
    if result.strip().casefold() != "t":
        raise SafetyError(
            "Validação pós-restore falhou: revisão Alembic, RLS/forçamento/policy "
            "ou integridade de estornos de cartão ausente."
        )
    return {
        "validated": True,
        "target_database": env["PGDATABASE"],
        "alembic_revision": "0042_card_purchase_rev_integrity",
        "tenant_rls_tables_checked": len(tenant_tables),
        "card_reversal_integrity": True,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("backup", "verify", "restore", "validate"):
        command = commands.add_parser(action)
        if action != "validate":
            command.add_argument("--archive", type=Path, required=True)
        if action == "restore":
            command.add_argument("--confirm-isolated-target", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "backup":
            result = backup(args.archive)
        elif args.action == "verify":
            result = verify(args.archive)
        elif args.action == "restore":
            result = restore(args.archive, confirm_isolated_target=args.confirm_isolated_target)
        else:
            result = validate_restored_database()
    except SafetyError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
