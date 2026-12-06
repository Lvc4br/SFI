"""Persist NF-e purpose and original key for return documents.

Revision ID: 0030_fiscal_return_reference
Revises: 0029_economic_indicator_cache
"""
from alembic import op
import sqlalchemy as sa

revision = "0030_fiscal_return_reference"
down_revision = "0029_economic_indicator_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "fiscal_documents",
        sa.Column("purpose_code", sa.String(length=1), nullable=True),
    )
    op.add_column(
        "fiscal_documents",
        sa.Column("referenced_access_key", sa.String(length=44), nullable=True),
    )
    op.create_check_constraint(
        "ck_fiscal_documents_purpose_code",
        "fiscal_documents",
        "purpose_code IS NULL OR purpose_code IN ('1','2','3','4')",
    )
    op.create_check_constraint(
        "ck_fiscal_documents_return_reference",
        "fiscal_documents",
        "(purpose_code = '4' AND referenced_access_key IS NOT NULL) OR "
        "(purpose_code IS DISTINCT FROM '4' AND referenced_access_key IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_fiscal_documents_return_reference",
        "fiscal_documents",
        type_="check",
    )
    op.drop_constraint(
        "ck_fiscal_documents_purpose_code",
        "fiscal_documents",
        type_="check",
    )
    op.drop_column("fiscal_documents", "referenced_access_key")
    op.drop_column("fiscal_documents", "purpose_code")
