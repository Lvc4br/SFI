from collections import defaultdict
from datetime import UTC, date, datetime, time
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.finance import Budget, Category, Transaction
from sfi_api.models.user import User
from sfi_api.schemas.reports import (
    BudgetPerformanceItem,
    BudgetPerformanceResponse,
    CashFlowPeriod,
    CashFlowReportResponse,
    ExpenseBreakdownResponse,
    ExpenseCategoryTotal,
)

router = APIRouter(prefix="/reports", tags=["reports"])


def _date_range(start_date: date, end_date: date) -> tuple[datetime, datetime]:
    if end_date < start_date:
        raise HTTPException(
            status_code=422,
            detail="A data final deve ser posterior à data inicial.",
        )
    return (
        datetime.combine(start_date, time.min, tzinfo=UTC),
        datetime.combine(end_date, time.max, tzinfo=UTC),
    )


@router.get("/cash-flow", response_model=CashFlowReportResponse)
async def cash_flow_report(
    start_date: date,
    end_date: date,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> CashFlowReportResponse:
    start, end = _date_range(start_date, end_date)
    rows = await session.execute(
        select(
            Transaction.transaction_type,
            Transaction.currency,
            Transaction.amount,
            Transaction.occurred_at,
        )
        .where(
            Transaction.user_id == user.id,
            Transaction.occurred_at >= start,
            Transaction.occurred_at <= end,
            Transaction.transfer_id.is_(None),
        )
        .order_by(Transaction.occurred_at)
    )
    totals: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(
        lambda: {"income": Decimal("0"), "expense": Decimal("0")}
    )
    for transaction_type, currency, amount, occurred_at in rows.all():
        if transaction_type in {"income", "expense"}:
            totals[(occurred_at.strftime("%Y-%m"), currency)][transaction_type] += amount
    periods = []
    for (period, currency), values in sorted(totals.items()):
        income = values["income"]
        expense = values["expense"]
        periods.append(
            CashFlowPeriod(
                period=period,
                currency=currency,
                income=income,
                expense=expense,
                net=income - expense,
            )
        )
    return CashFlowReportResponse(start_date=start_date, end_date=end_date, periods=periods)


@router.get("/expense-breakdown", response_model=ExpenseBreakdownResponse)
async def expense_breakdown_report(
    start_date: date,
    end_date: date,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> ExpenseBreakdownResponse:
    start, end = _date_range(start_date, end_date)
    rows = await session.execute(
        select(Transaction.category_id, Category.name, Transaction.currency, Transaction.amount)
        .outerjoin(
            Category,
            (Category.id == Transaction.category_id) & (Category.user_id == Transaction.user_id),
        )
        .where(
            Transaction.user_id == user.id,
            Transaction.transaction_type == "expense",
            Transaction.occurred_at >= start,
            Transaction.occurred_at <= end,
            Transaction.transfer_id.is_(None),
        )
    )
    totals: dict[tuple[str | None, str, str], Decimal] = defaultdict(lambda: Decimal("0"))
    grand_totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for category_id, category_name, currency, amount in rows.all():
        key = (
            str(category_id) if category_id else None,
            category_name or "Sem categoria",
            currency,
        )
        totals[key] += amount
        grand_totals[currency] += amount
    result = [
        ExpenseCategoryTotal(
            category_id=category_id,
            category_name=category_name,
            currency=currency,
            total=amount,
            percentage=(amount / grand_totals[currency] * 100).quantize(Decimal("0.01")),
        )
        for (category_id, category_name, currency), amount in sorted(totals.items())
    ]
    return ExpenseBreakdownResponse(start_date=start_date, end_date=end_date, totals=result)


@router.get("/budget-performance", response_model=BudgetPerformanceResponse)
async def budget_performance_report(
    period: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> BudgetPerformanceResponse:
    budgets = await session.scalars(
        select(Budget).where(Budget.user_id == user.id, Budget.period == period)
    )
    items = []
    for budget in budgets.all():
        month_start = datetime.strptime(period, "%Y-%m").replace(tzinfo=UTC)
        if month_start.month == 12:
            month_end = datetime(month_start.year + 1, 1, 1, tzinfo=UTC)
        else:
            month_end = datetime(month_start.year, month_start.month + 1, 1, tzinfo=UTC)
        spent = await session.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                Transaction.user_id == user.id,
                Transaction.category_id == budget.category_id,
                Transaction.currency == budget.currency,
                Transaction.transaction_type == "expense",
                Transaction.occurred_at >= month_start,
                Transaction.occurred_at < month_end,
                Transaction.transfer_id.is_(None),
            )
        )
        spent_amount = Decimal(spent or 0)
        category = await session.scalar(
            select(Category).where(Category.id == budget.category_id, Category.user_id == user.id)
        )
        items.append(
            BudgetPerformanceItem(
                category_id=str(budget.category_id),
                category_name=category.name if category else "Categoria",
                currency=budget.currency,
                limit_amount=budget.limit_amount,
                spent=spent_amount,
                remaining=budget.limit_amount - spent_amount,
                usage_percentage=(
                    (spent_amount / budget.limit_amount * 100).quantize(Decimal("0.01"))
                ),
            )
        )
    return BudgetPerformanceResponse(period=period, items=items)
