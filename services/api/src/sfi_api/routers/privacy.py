import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models import (
    Account,
    BankStatementEntry,
    BankStatementImport,
    Budget,
    CatalogPriceObservation,
    CatalogProduct,
    CatalogProductVariant,
    Category,
    CreditCard,
    CreditCardInstallment,
    CreditCardInvoice,
    CreditCardInvoicePayment,
    CreditCardPurchase,
    CreditCardPurchaseReversal,
    CreditCardPurchaseReversalAllocation,
    Debt,
    DebtPayment,
    FiscalDocument,
    FiscalDocumentItem,
    FiscalReturnReview,
    GoalContribution,
    InvestmentEvent,
    InvestmentInstrumentMapping,
    InvestmentPosition,
    InvestmentQuoteObservation,
    InvestmentValuation,
    PantryLot,
    PantryMovement,
    PantryNotificationPreference,
    PantryOperation,
    PantryProduct,
    PatrimonyItem,
    PdfExtractionResult,
    PrivateObject,
    Recurrence,
    SavingsGoal,
    ShoppingList,
    ShoppingListItem,
    Transaction,
    Transfer,
    TransferReversal,
    User,
    WorkerJob,
)

router = APIRouter(prefix="/privacy", tags=["privacy"])


def _serialize_value(value):
    return format(value, "f") if isinstance(value, Decimal) else value


def _serialize_rows(rows) -> list[dict]:
    # Never expose credentials, queue payloads, opaque storage keys, or private
    # lease/idempotency material through a user-facing data export.
    excluded_fields = {
        "idempotency_key",
        "lease_token",
        "object_key",
        "payload",
        "request_hash",
    }
    return [
        {
            column.name: _serialize_value(getattr(row, column.name))
            for column in row.__table__.columns
            if column.name not in excluded_fields
            and column.name != "sha256"
            and not column.name.endswith("_sha256")
        }
        for row in rows
    ]


async def _user_rows(session: AsyncSession, model, user_id: uuid.UUID) -> list:
    primary_key_columns = tuple(model.__table__.primary_key.columns)
    result = await session.scalars(
        select(model)
        .where(model.user_id == user_id)
        .order_by(*primary_key_columns)
    )
    return result.all()


@router.get("/export")
async def export_user_data(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> JSONResponse:
    exported_at = datetime.now(UTC)
    data = {
        "schema_version": "1.2",
        "exported_at": exported_at,
        "user": {
            "id": user.id,
            "email": user.email,
            "is_active": user.is_active,
            "created_at": user.created_at,
            "updated_at": user.updated_at,
        },
        "accounts": _serialize_rows(await _user_rows(session, Account, user.id)),
        "categories": _serialize_rows(await _user_rows(session, Category, user.id)),
        "transactions": _serialize_rows(await _user_rows(session, Transaction, user.id)),
        "transfers": _serialize_rows(await _user_rows(session, Transfer, user.id)),
        "transfer_reversals": _serialize_rows(
            await _user_rows(session, TransferReversal, user.id)
        ),
        "budgets": _serialize_rows(await _user_rows(session, Budget, user.id)),
        "recurrences": _serialize_rows(await _user_rows(session, Recurrence, user.id)),
        "credit_cards": _serialize_rows(await _user_rows(session, CreditCard, user.id)),
        "credit_card_invoices": _serialize_rows(
            await _user_rows(session, CreditCardInvoice, user.id)
        ),
        "credit_card_purchases": _serialize_rows(
            await _user_rows(session, CreditCardPurchase, user.id)
        ),
        "credit_card_installments": _serialize_rows(
            await _user_rows(session, CreditCardInstallment, user.id)
        ),
        "credit_card_invoice_payments": _serialize_rows(
            await _user_rows(session, CreditCardInvoicePayment, user.id)
        ),
        "credit_card_purchase_reversals": _serialize_rows(
            await _user_rows(session, CreditCardPurchaseReversal, user.id)
        ),
        "credit_card_purchase_reversal_allocations": _serialize_rows(
            await _user_rows(session, CreditCardPurchaseReversalAllocation, user.id)
        ),
        "debts": _serialize_rows(await _user_rows(session, Debt, user.id)),
        "debt_payments": _serialize_rows(await _user_rows(session, DebtPayment, user.id)),
        "savings_goals": _serialize_rows(await _user_rows(session, SavingsGoal, user.id)),
        "goal_contributions": _serialize_rows(
            await _user_rows(session, GoalContribution, user.id)
        ),
        "patrimony_items": _serialize_rows(
            await _user_rows(session, PatrimonyItem, user.id)
        ),
        "investment_positions": _serialize_rows(
            await _user_rows(session, InvestmentPosition, user.id)
        ),
        "investment_events": _serialize_rows(
            await _user_rows(session, InvestmentEvent, user.id)
        ),
        "investment_valuations": _serialize_rows(
            await _user_rows(session, InvestmentValuation, user.id)
        ),
        "investment_instrument_mappings": _serialize_rows(
            await _user_rows(session, InvestmentInstrumentMapping, user.id)
        ),
        "investment_quote_observations": _serialize_rows(
            await _user_rows(session, InvestmentQuoteObservation, user.id)
        ),
        "catalog_products": _serialize_rows(
            await _user_rows(session, CatalogProduct, user.id)
        ),
        "catalog_product_variants": _serialize_rows(
            await _user_rows(session, CatalogProductVariant, user.id)
        ),
        "catalog_price_observations": _serialize_rows(
            await _user_rows(session, CatalogPriceObservation, user.id)
        ),
        "pantry_products": _serialize_rows(
            await _user_rows(session, PantryProduct, user.id)
        ),
        "pantry_lots": _serialize_rows(await _user_rows(session, PantryLot, user.id)),
        "pantry_operations": _serialize_rows(
            await _user_rows(session, PantryOperation, user.id)
        ),
        "pantry_movements": _serialize_rows(
            await _user_rows(session, PantryMovement, user.id)
        ),
        "pantry_notification_preferences": _serialize_rows(
            await _user_rows(session, PantryNotificationPreference, user.id)
        ),
        "shopping_lists": _serialize_rows(await _user_rows(session, ShoppingList, user.id)),
        "shopping_list_items": _serialize_rows(
            await _user_rows(session, ShoppingListItem, user.id)
        ),
        "fiscal_documents": _serialize_rows(
            await _user_rows(session, FiscalDocument, user.id)
        ),
        "fiscal_document_items": _serialize_rows(
            await _user_rows(session, FiscalDocumentItem, user.id)
        ),
        "fiscal_return_reviews": _serialize_rows(
            await _user_rows(session, FiscalReturnReview, user.id)
        ),
        "pdf_extraction_results": _serialize_rows(
            await _user_rows(session, PdfExtractionResult, user.id)
        ),
        "bank_statement_imports": _serialize_rows(
            await _user_rows(session, BankStatementImport, user.id)
        ),
        "bank_statement_entries": _serialize_rows(
            await _user_rows(session, BankStatementEntry, user.id)
        ),
        "worker_jobs": _serialize_rows(await _user_rows(session, WorkerJob, user.id)),
        "private_objects": _serialize_rows(await _user_rows(session, PrivateObject, user.id)),
    }
    filename = f"sfi-data-export-{exported_at:%Y%m%dT%H%M%SZ}.json"
    return JSONResponse(
        content=jsonable_encoder(data),
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
