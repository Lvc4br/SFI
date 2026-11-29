"""Enable row-level security for user-owned financial data.

Revision ID: 0012_tenant_rls
Revises: 0011_password_reset_tokens
"""

from alembic import op

revision = "0012_tenant_rls"
down_revision = "0011_password_reset_tokens"
branch_labels = None
depends_on = None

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
)


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        if table == "users":
            policy = """
                id = NULLIF(current_setting('app.user_id', true), '')::uuid
                OR email = NULLIF(current_setting('app.auth_email', true), '')
            """
        elif table == "refresh_tokens":
            policy = """
                user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                OR token_hash = NULLIF(current_setting('app.refresh_token_hash', true), '')
            """
        elif table == "password_reset_tokens":
            policy = """
                user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
                OR token_hash = NULLIF(
                    current_setting('app.password_reset_token_hash', true), ''
                )
            """
        else:
            policy = """
                user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            """
        op.execute(
            f"""
            CREATE POLICY sfi_user_isolation ON {table}
            USING ({policy})
            WITH CHECK ({policy})
            """
        )


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS sfi_user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
