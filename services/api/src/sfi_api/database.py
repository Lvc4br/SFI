from collections.abc import AsyncIterator

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session

from sfi_api.config import get_settings

settings = get_settings()

RLS_REQUIRED_TABLES = (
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
    "worker_jobs",
    "private_objects",
    "pdf_extraction_results",
)


@event.listens_for(Session, "after_begin")
def _apply_row_level_security_context(session, transaction, connection):
    if connection.dialect.name != "postgresql":
        return
    if settings.database_runtime_role:
        connection.execute(text(f'SET LOCAL ROLE "{settings.database_runtime_role}"'))
    user_id = session.info.get("user_id")
    if user_id is not None:
        connection.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": str(user_id)},
        )


_engine = None
_session_factory = None


def _async_database_url(value: str):
    url = make_url(value)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+asyncpg")
    query = dict(url.query)
    sslmode = query.pop("sslmode", None)
    if sslmode and "ssl" not in query:
        query["ssl"] = sslmode
    query.pop("channel_binding", None)
    return url.set(query=query)


def _is_neon_pooler_url(value: str) -> bool:
    url = make_url(value)
    return bool(url.host and "-pooler" in url.host.lower())


if settings.database_url:
    database_url = _async_database_url(settings.database_url)
    connect_args = (
        {"statement_cache_size": 0}
        if _is_neon_pooler_url(settings.database_url)
        else {}
    )
    _engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args=connect_args,
    )

    _session_factory = async_sessionmaker(
        _engine,
        expire_on_commit=False,
    )


async def set_tenant_context(session: AsyncSession, user_id) -> None:
    session.info["user_id"] = str(user_id)
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": str(user_id)},
        )


async def set_auth_email_context(session: AsyncSession, email: str) -> None:
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.auth_email', :email, true)"),
            {"email": email},
        )


async def set_refresh_token_context(session: AsyncSession, token_hash: str) -> None:
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.refresh_token_hash', :token_hash, true)"),
            {"token_hash": token_hash},
        )


async def set_password_reset_context(session: AsyncSession, token_hash: str) -> None:
    if session.get_bind().dialect.name == "postgresql":
        await session.execute(
            text(
                "SELECT set_config('app.password_reset_token_hash', :token_hash, true)"
            ),
            {"token_hash": token_hash},
        )


async def get_session() -> AsyncIterator[AsyncSession]:
    if _session_factory is None:
        raise RuntimeError("SFI_DATABASE_URL não foi configurada.")
    async with _session_factory() as session:
        yield session


async def check_database() -> bool:
    if _session_factory is None:
        return False
    async with _session_factory() as session:
        if session.get_bind().dialect.name != "postgresql":
            await session.execute(text("SELECT 1"))
            return True
        result = await session.execute(
            text(
                """
                SELECT current_user AS runtime_user,
                       COALESCE(
                           (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user),
                           false
                       ) AS bypasses_rls,
                       (
                           SELECT count(*)
                           FROM pg_class AS c
                           JOIN pg_namespace AS n ON n.oid = c.relnamespace
                           WHERE n.nspname = 'public'
                             AND c.relkind = 'r'
                             AND c.relname IN (
                                 'users', 'accounts', 'categories', 'transactions',
                                 'transfers', 'budgets', 'recurrences',
                                 'revoked_access_tokens', 'refresh_tokens',
                                 'shopping_lists', 'shopping_list_items',
                                 'transfer_reversals', 'password_reset_tokens',
                                 'credit_cards', 'credit_card_invoices',
                                 'credit_card_purchases', 'credit_card_installments',
                                 'credit_card_invoice_payments', 'credit_card_purchase_reversals',
                                 'credit_card_purchase_reversal_allocations', 'debts', 'debt_payments',
                                 'savings_goals', 'goal_contributions', 'patrimony_items',
                                 'bank_statement_imports', 'bank_statement_entries',
                                 'fiscal_documents', 'fiscal_document_items',
                                 'catalog_products', 'catalog_product_variants',
                                 'catalog_price_observations',
                                 'pantry_notification_preferences',
                                 'pantry_products', 'pantry_lots',
                                 'pantry_operations', 'pantry_movements',
                                 'fiscal_return_reviews',
                                 'investment_positions', 'investment_valuations',
                                 'investment_events', 'investment_instrument_mappings', 'worker_jobs', 'private_objects', 'pdf_extraction_results'
                             )
                             AND c.relrowsecurity
                             AND c.relforcerowsecurity
                             AND EXISTS (
                                 SELECT 1
                                 FROM pg_policies AS p
                                 WHERE p.schemaname = n.nspname
                                   AND p.tablename = c.relname
                                   AND p.policyname = 'sfi_user_isolation'
                             )
                       ) AS rls_table_count,
                       to_regclass('public.rate_limit_buckets') IS NOT NULL
                           AS rate_limit_table_exists
                """
            )
        )
        row = result.one()
        if settings.database_runtime_role and (
            row.runtime_user != settings.database_runtime_role
            or row.bypasses_rls
            or row.rls_table_count != len(RLS_REQUIRED_TABLES)
            or not row.rate_limit_table_exists
        ):
            raise RuntimeError(
                "A conexão não está usando o papel de runtime seguro ou faltam políticas RLS."
            )

    return True


async def dispose_database() -> None:
    if _engine is not None:
        await _engine.dispose()
