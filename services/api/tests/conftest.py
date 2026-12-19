import asyncio
import importlib.util
import os
from pathlib import Path

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sfi_api.config import Settings
from sfi_api.database import get_session
from sfi_api.main import app
from sfi_api.models import Base


@pytest.fixture
def test_client(tmp_path, monkeypatch):
    database_path = tmp_path / "sfi-test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare_database():
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(prepare_database())

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    test_settings = Settings(
        jwt_secret_key="test-only-secret-key-with-at-least-32-bytes",
        cors_origins="http://localhost:5173",
    )
    for target in (
        "sfi_api.security.get_settings",
        "sfi_api.session_security.get_settings",
        "sfi_api.routers.auth.get_settings",
        "sfi_api.dependencies.get_settings",
    ):
        monkeypatch.setattr(target, lambda settings=test_settings: settings)

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    asyncio.run(engine.dispose())


@pytest.fixture
def postgres_test_runner(monkeypatch):
    database_url = os.getenv("SFI_TEST_POSTGRES_URL")
    if not database_url:
        pytest.skip("SFI_TEST_POSTGRES_URL não configurada.")

    parsed_database_url = make_url(database_url)
    database_name = parsed_database_url.database or ""
    if not database_name.endswith(("_test", "_ci")):
        raise RuntimeError(
            "SFI_TEST_POSTGRES_URL precisa apontar para um banco com sufixo "
            "'_test' ou '_ci'; o fixture recria todas as tabelas."
        )

    login_role = parsed_database_url.username
    if not login_role or not login_role.replace("_", "").isalnum():
        pytest.fail("O usuário de SFI_TEST_POSTGRES_URL precisa ser um identificador SQL simples.")

    monkeypatch.setattr(
        "sfi_api.security.get_settings",
        lambda: Settings(jwt_secret_key="test-only-secret-key-with-at-least-32-bytes"),
    )
    monkeypatch.setattr(
        "sfi_api.database.settings.database_runtime_role",
        "sfi_runtime",
    )

    tenant_tables = (
        "users",
        "accounts",
        "categories",
        "transactions",
        "transfers",
        "budgets",
        "recurrences",
        "revoked_access_tokens",
        "refresh_tokens",
        "password_reset_tokens",
        "shopping_lists",
        "shopping_list_items",
        "transfer_reversals",
        "debts",
        "debt_payments",
        "savings_goals",
        "goal_contributions",
        "patrimony_items",
        "fiscal_documents",
        "fiscal_document_items",
        "catalog_products",
        "catalog_product_variants",
        "catalog_price_observations",
        "pantry_notification_preferences",
        "pantry_products",
        "pantry_lots",
        "pantry_operations",
        "pantry_movements",
        "fiscal_return_reviews",
        "investment_positions",
        "investment_valuations",
        "investment_events",
        "investment_instrument_mappings",
        "investment_quote_observations",
        "worker_jobs",
        "private_objects",
        "pdf_extraction_results",
        "bank_statement_imports",
        "bank_statement_entries",
        "credit_cards",
        "credit_card_invoices",
        "credit_card_purchases",
        "credit_card_installments",
        "credit_card_invoice_payments",
        "credit_card_purchase_reversals",
        "credit_card_purchase_reversal_allocations",
    )

    def apply_card_reversal_integrity_migration(sync_connection):
        migration_path = (
            Path(__file__).resolve().parents[1]
            / "migrations"
            / "versions"
            / "0042_card_purchase_reversal_integrity.py"
        )
        spec = importlib.util.spec_from_file_location(
            "sfi_card_reversal_integrity_migration", migration_path
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("Não foi possível carregar a migration de integridade do estorno.")
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        context = MigrationContext.configure(sync_connection)
        with Operations.context(context):
            migration.upgrade()

    def run_scenario(scenario):
        async def execute():
            admin_engine = create_async_engine(database_url)

            async def reset_database():
                async with admin_engine.begin() as connection:
                    await connection.execute(text("""
                        DO $$
                        DECLARE policy_record record;
                        BEGIN
                            IF to_regclass('public.private_objects') IS NOT NULL THEN
                                FOR policy_record IN
                                    SELECT policyname
                                    FROM pg_policies
                                    WHERE schemaname = 'public'
                                      AND tablename = 'private_objects'
                                LOOP
                                    EXECUTE format(
                                        'DROP POLICY IF EXISTS %I ON public.private_objects',
                                        policy_record.policyname
                                    );
                                END LOOP;
                            END IF;
                        END
                        $$;
                    """))
                    await connection.execute(text("DROP TABLE IF EXISTS pdf_extraction_results CASCADE"))
                    await connection.execute(text("DROP TABLE IF EXISTS private_objects CASCADE"))
                    await connection.execute(
                        text(
                            "DROP FUNCTION IF EXISTS "
                            "sfi_validate_card_purchase_reversal_complete() CASCADE"
                        )
                    )
                    await connection.execute(
                        text(
                            "DROP FUNCTION IF EXISTS "
                            "sfi_validate_card_purchase_reversal_allocation() CASCADE"
                        )
                    )
                    await connection.run_sync(Base.metadata.drop_all)
                    await connection.run_sync(Base.metadata.create_all)
                    await connection.run_sync(apply_card_reversal_integrity_migration)
                    await connection.execute(
                        text(
                            """
                            DO $$
                            BEGIN
                                IF NOT EXISTS (
                                    SELECT 1 FROM pg_roles WHERE rolname = 'sfi_runtime'
                                ) THEN
                                    CREATE ROLE sfi_runtime
                                        NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
                                        NOINHERIT NOBYPASSRLS;
                                END IF;
                            END
                            $$;
                            """
                        )
                    )
                    await connection.execute(
                        text(
                            "ALTER ROLE sfi_runtime NOLOGIN NOSUPERUSER NOCREATEDB "
                            "NOCREATEROLE NOINHERIT NOBYPASSRLS"
                        )
                    )
                    worker_role_exists = await connection.scalar(
                        text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sfi_worker')")
                    )
                    if not worker_role_exists:
                        await connection.execute(
                            text(
                                "CREATE ROLE sfi_worker NOLOGIN NOSUPERUSER NOCREATEDB "
                                "NOCREATEROLE NOINHERIT NOBYPASSRLS"
                            )
                        )
                    await connection.execute(text("GRANT USAGE ON SCHEMA public TO sfi_runtime"))
                    await connection.execute(text("GRANT USAGE ON SCHEMA public TO sfi_worker"))
                    await connection.execute(text("GRANT SELECT, UPDATE ON worker_jobs TO sfi_worker"))
                    await connection.execute(text("GRANT SELECT ON private_objects TO sfi_worker"))
                    await connection.execute(text("GRANT UPDATE (deleted_at) ON private_objects TO sfi_worker"))
                    await connection.execute(text("GRANT INSERT ON pdf_extraction_results TO sfi_worker"))
                    await connection.execute(text(f'GRANT sfi_worker TO "{login_role}"'))
                    await connection.execute(
                        text(
                            "GRANT SELECT, INSERT, UPDATE, DELETE "
                            "ON ALL TABLES IN SCHEMA public TO sfi_runtime"
                        )
                    )
                    await connection.execute(
                        text(f'GRANT sfi_runtime TO "{login_role}"')
                    )
                    for table in tenant_tables:
                        await connection.execute(
                            text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
                        )
                        await connection.execute(
                            text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
                        )
                        if table == "users":
                            policy = """
                                id = NULLIF(current_setting('app.user_id', true), '')::uuid
                                OR email = NULLIF(current_setting('app.auth_email', true), '')
                            """
                        elif table == "refresh_tokens":
                            policy = """
                                user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                                OR token_hash = NULLIF(
                                    current_setting('app.refresh_token_hash', true), ''
                                )
                            """
                        elif table == "password_reset_tokens":
                            policy = """
                                user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                                OR token_hash = NULLIF(
                                    current_setting('app.password_reset_token_hash', true), ''
                                )
                            """
                        else:
                            policy = (
                                "user_id = NULLIF(current_setting('app.user_id', true), '')::uuid"
                            )
                        await connection.execute(
                            text(
                                f"""
                                CREATE POLICY sfi_user_isolation ON {table}
                                USING ({policy})
                                WITH CHECK ({policy})
                                """
                            )
                        )
                        if table == "worker_jobs":
                            await connection.execute(
                                text("""
                                    CREATE POLICY sfi_worker_queue_access ON worker_jobs
                                    USING (current_user = 'sfi_worker')
                                    WITH CHECK (current_user = 'sfi_worker')
                                """)
                            )
                        if table == "pdf_extraction_results":
                            await connection.execute(
                                text("""
                                    CREATE POLICY sfi_worker_result_insert
                                    ON pdf_extraction_results
                                    FOR INSERT
                                    WITH CHECK (
                                        current_user = 'sfi_worker'
                                        AND status = 'pending_review'
                                        AND reviewed_at IS NULL
                                        AND EXISTS (
                                            SELECT 1
                                            FROM worker_jobs AS job
                                            WHERE job.id = pdf_extraction_results.job_id
                                              AND job.user_id = pdf_extraction_results.user_id
                                              AND job.status = 'processing'
                                              AND job.locked_until > now()
                                              AND job.lease_token = pdf_extraction_results.lease_token
                                              AND job.payload ->> 'private_object_id' = pdf_extraction_results.private_object_id::text
                                        )
                                        AND EXISTS (
                                            SELECT 1 FROM private_objects AS object
                                            WHERE object.id = pdf_extraction_results.private_object_id
                                              AND object.user_id = pdf_extraction_results.user_id
                                              AND object.sha256 = pdf_extraction_results.content_sha256
                                              AND object.deleted_at IS NULL
                                              AND (object.expires_at IS NULL OR object.expires_at > now())
                                        )
                                    )
                                """)
                            )
                        if table == "private_objects":
                            await connection.execute(
                                text("""
                                    CREATE POLICY sfi_worker_active_job_object_read
                                    ON private_objects
                                    FOR SELECT
                                    USING (
                                        current_user = 'sfi_worker'
                                        AND EXISTS (
                                            SELECT 1
                                            FROM worker_jobs AS job
                                            WHERE job.user_id = private_objects.user_id
                                              AND job.status = 'processing'
                                              AND job.locked_until > now()
                                              AND job.payload ->> 'private_object_id' = private_objects.id::text
                                        )
                                    )
                                """)
                            )
                            await connection.execute(
                                text("""
                                    CREATE POLICY sfi_worker_expired_object_cleanup_read
                                    ON private_objects
                                    FOR SELECT
                                    USING (
                                        current_user = 'sfi_worker'
                                        AND deleted_at IS NULL
                                        AND expires_at IS NOT NULL
                                        AND expires_at <= now()
                                        AND NOT EXISTS (
                                            SELECT 1 FROM worker_jobs AS job
                                            WHERE job.user_id = private_objects.user_id
                                              AND job.payload ->> 'private_object_id' = private_objects.id::text
                                              AND job.status IN ('queued', 'processing')
                                        )
                                    )
                                """)
                            )
                            await connection.execute(
                                text("""
                                    CREATE POLICY sfi_worker_expired_object_cleanup_deleted_read
                                    ON private_objects
                                    FOR SELECT
                                    USING (
                                        current_user = 'sfi_worker'
                                        AND deleted_at IS NOT NULL
                                        AND expires_at IS NOT NULL
                                        AND expires_at <= now()
                                        AND NOT EXISTS (
                                            SELECT 1 FROM worker_jobs AS job
                                            WHERE job.user_id = private_objects.user_id
                                              AND job.payload ->> 'private_object_id' = private_objects.id::text
                                              AND job.status IN ('queued', 'processing')
                                        )
                                    )
                                """)
                            )
                            await connection.execute(
                                text("""
                                    CREATE POLICY sfi_worker_expired_object_cleanup_update
                                    ON private_objects
                                    FOR UPDATE
                                    USING (
                                        current_user = 'sfi_worker'
                                        AND deleted_at IS NULL
                                        AND expires_at IS NOT NULL
                                        AND expires_at <= now()
                                        AND NOT EXISTS (
                                            SELECT 1 FROM worker_jobs AS job
                                            WHERE job.user_id = private_objects.user_id
                                              AND job.payload ->> 'private_object_id' = private_objects.id::text
                                              AND job.status IN ('queued', 'processing')
                                        )
                                    )
                                    WITH CHECK (deleted_at IS NOT NULL)
                                """)
                            )

            await reset_database()
            runtime_engine = create_async_engine(database_url, pool_size=5, max_overflow=5)

            factory = async_sessionmaker(runtime_engine, expire_on_commit=False)

            async def override_session():
                async with factory() as session:
                    yield session

            app.dependency_overrides[get_session] = override_session
            try:
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="http://test",
                ) as client:
                    await scenario(client, factory)
            finally:
                app.dependency_overrides.clear()
                await runtime_engine.dispose()
                async with admin_engine.begin() as connection:
                    await connection.execute(text("""
                        DO $$
                        DECLARE policy_record record;
                        BEGIN
                            IF to_regclass('public.private_objects') IS NOT NULL THEN
                                FOR policy_record IN
                                    SELECT policyname
                                    FROM pg_policies
                                    WHERE schemaname = 'public'
                                      AND tablename = 'private_objects'
                                LOOP
                                    EXECUTE format(
                                        'DROP POLICY IF EXISTS %I ON public.private_objects',
                                        policy_record.policyname
                                    );
                                END LOOP;
                            END IF;
                        END
                        $$;
                    """))
                    has_pdf_results = await connection.scalar(
                        text("SELECT to_regclass('public.pdf_extraction_results') IS NOT NULL")
                    )
                    if has_pdf_results:
                        await connection.execute(
                            text("DROP POLICY IF EXISTS sfi_worker_result_insert ON pdf_extraction_results")
                        )
                    await connection.run_sync(Base.metadata.drop_all)
                await admin_engine.dispose()

        asyncio.run(execute())

    return run_scenario
