import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from sfi_api.database import _async_database_url
from sfi_api.models import Base

TENANT_TABLES = (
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
    "credit_cards",
    "credit_card_invoices",
    "credit_card_purchases",
    "credit_card_installments",
    "credit_card_invoice_payments",
    "credit_card_purchase_reversals",
    "credit_card_purchase_reversal_allocations",
    "debts",
    "debt_payments",
    "savings_goals",
    "goal_contributions",
    "patrimony_items",
    "bank_statement_imports",
    "bank_statement_entries",
    "fiscal_documents",
    "fiscal_document_items",
    "pantry_products",
    "pantry_lots",
    "pantry_operations",
    "pantry_movements",
    "catalog_products",
    "catalog_product_variants",
    "catalog_price_observations",
    "pantry_notification_preferences",
    "fiscal_return_reviews",
    "investment_positions",
    "investment_valuations",
    "investment_events",
    "worker_jobs",
    "private_objects",
    "pdf_extraction_results",
)


async def main() -> None:
    if not Base.metadata.tables:
        raise RuntimeError("Metadados SQLAlchemy não carregados.")

    from sfi_api.config import get_settings

    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("SFI_DATABASE_URL não configurada.")

    engine = create_async_engine(_async_database_url(settings.database_url))
    try:
        names = ", ".join(f"'{name}'" for name in TENANT_TABLES)
        async with engine.begin() as connection:
            await connection.execute(text('SET LOCAL ROLE "sfi_runtime"'))
            role_result = await connection.execute(
                text(
                    """
                    SELECT current_user AS runtime_user,
                           (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user)
                               AS bypasses_rls
                    """
                )
            )
            role_state = role_result.one()
            rate_limit_ready = await connection.scalar(
                text(
                    """
                    SELECT to_regclass('public.rate_limit_buckets') IS NOT NULL
                       AND has_table_privilege(
                           current_user,
                           'public.rate_limit_buckets',
                           'INSERT'
                       )
                    """
                )
            )
            if not rate_limit_ready:
                raise RuntimeError("A tabela compartilhada de rate limiting não está acessível.")
            result = await connection.execute(
                text(
                    f"""
                    SELECT table_name,
                           bool_or(rowsecurity) AS rls_enabled,
                           bool_or(force_rls) AS force_rls,
                           bool_or(policy_name = 'sfi_user_isolation') AS policy_present
                    FROM (
                        SELECT c.relname AS table_name,
                               c.relrowsecurity AS rowsecurity,
                               c.relforcerowsecurity AS force_rls,
                               p.policyname AS policy_name
                        FROM pg_class AS c
                        JOIN pg_namespace AS n ON n.oid = c.relnamespace
                        LEFT JOIN pg_policies AS p
                          ON p.schemaname = n.nspname
                         AND p.tablename = c.relname
                        WHERE n.nspname = 'public'
                          AND c.relkind = 'r'
                          AND c.relname IN ({names})
                    ) AS tenant_policies
                    GROUP BY table_name
                    ORDER BY table_name
                    """
                )
            )
            rows = result.mappings().all()
        by_name = {row["table_name"]: row for row in rows}
        failures = [
            name
            for name in TENANT_TABLES
            if name not in by_name
            or not by_name[name]["rls_enabled"]
            or not by_name[name]["force_rls"]
            or not by_name[name]["policy_present"]
        ]
        if role_state.runtime_user != "sfi_runtime" or role_state.bypasses_rls:
            raise RuntimeError("O papel sfi_runtime não está ativo ou possui BYPASSRLS.")
        if failures:
            raise RuntimeError(
                "RLS ausente, não forçado ou sem política em: " + ", ".join(failures)
            )
        async with engine.begin() as connection:
            await connection.execute(text('SET LOCAL ROLE "sfi_worker"'))
            worker_result = await connection.execute(
                text("""
                    SELECT current_user AS worker_user,
                           (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user)
                               AS bypasses_rls,
                           has_table_privilege(current_user, 'public.worker_jobs', 'SELECT')
                               AS can_read_queue,
                           has_table_privilege(current_user, 'public.worker_jobs', 'UPDATE')
                               AS can_update_queue,
                           has_table_privilege(current_user, 'public.private_objects', 'SELECT')
                               AS can_read_private_object_metadata,
                           has_table_privilege(current_user, 'public.private_objects', 'INSERT')
                               AS can_insert_private_object_metadata,
                           (
                               has_table_privilege(current_user, 'public.private_objects', 'UPDATE')
                               OR has_table_privilege(current_user, 'public.private_objects', 'DELETE')
                           ) AS can_mutate_private_object_metadata,
                           has_column_privilege(
                               current_user, 'public.private_objects', 'deleted_at', 'UPDATE'
                           ) AS can_mark_private_object_deleted,
                           has_column_privilege(
                               current_user, 'public.private_objects', 'object_key', 'UPDATE'
                           ) AS can_change_private_object_key,
                           has_table_privilege(
                               current_user, 'public.pdf_extraction_results', 'INSERT'
                           ) AS can_insert_pdf_extraction_result,
                           has_table_privilege(
                               current_user, 'public.pdf_extraction_results', 'SELECT'
                           ) AS can_read_pdf_extraction_result,
                           has_table_privilege(
                               current_user, 'public.pdf_extraction_results', 'UPDATE'
                           ) AS can_update_pdf_extraction_result,
                           has_table_privilege(current_user, 'public.transactions', 'SELECT')
                               AS can_read_ledger,
                           EXISTS (
                               SELECT 1
                               FROM pg_policies
                               WHERE schemaname = 'public'
                                 AND tablename = 'private_objects'
                                 AND policyname = 'sfi_worker_active_job_object_read'
                           ) AS has_active_job_object_policy,
                           EXISTS (
                               SELECT 1 FROM pg_policies
                               WHERE schemaname = 'public'
                                 AND tablename = 'private_objects'
                                 AND policyname = 'sfi_worker_expired_object_cleanup_read'
                           ) AS has_expired_object_cleanup_read_policy,
                           EXISTS (
                               SELECT 1 FROM pg_policies
                               WHERE schemaname = 'public'
                                 AND tablename = 'private_objects'
                                 AND policyname = 'sfi_worker_expired_object_cleanup_deleted_read'
                           ) AS has_deleted_object_cleanup_read_policy,
                           EXISTS (
                               SELECT 1 FROM pg_policies
                               WHERE schemaname = 'public'
                                 AND tablename = 'private_objects'
                                 AND policyname = 'sfi_worker_expired_object_cleanup_update'
                           ) AS has_expired_object_cleanup_update_policy,
                           EXISTS (
                               SELECT 1 FROM pg_policies
                               WHERE schemaname = 'public'
                                 AND tablename = 'pdf_extraction_results'
                                 AND policyname = 'sfi_worker_result_insert'
                           ) AS has_pdf_result_insert_policy
                """)
            )
            worker = worker_result.one()
            if (
                worker.worker_user != "sfi_worker"
                or worker.bypasses_rls
                or not worker.can_read_queue
                or not worker.can_update_queue
                or not worker.can_read_private_object_metadata
                or worker.can_insert_private_object_metadata
                or worker.can_mutate_private_object_metadata
                or not worker.can_mark_private_object_deleted
                or worker.can_change_private_object_key
                or not worker.can_insert_pdf_extraction_result
                or worker.can_read_pdf_extraction_result
                or worker.can_update_pdf_extraction_result
                or not worker.has_active_job_object_policy
                or not worker.has_expired_object_cleanup_read_policy
                or not worker.has_deleted_object_cleanup_read_policy
                or not worker.has_expired_object_cleanup_update_policy
                or not worker.has_pdf_result_insert_policy
                or worker.can_read_ledger
            ):
                raise RuntimeError("O papel sfi_worker não respeita o privilégio mínimo esperado.")
        print(f"RLS verificado em {len(TENANT_TABLES)} tabelas multiusuário; papel worker isolado.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
