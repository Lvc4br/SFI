from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class CashFlowPeriod(BaseModel):
    period: str
    currency: str
    income: Decimal
    expense: Decimal
    net: Decimal


class CashFlowReportResponse(BaseModel):
    start_date: date
    end_date: date
    periods: list[CashFlowPeriod]


class ExpenseCategoryTotal(BaseModel):
    category_id: str | None
    category_name: str
    currency: str
    total: Decimal
    percentage: Decimal


class ExpenseBreakdownResponse(BaseModel):
    start_date: date
    end_date: date
    totals: list[ExpenseCategoryTotal]


class BudgetPerformanceItem(BaseModel):
    category_id: str
    category_name: str
    currency: str
    limit_amount: Decimal
    spent: Decimal
    remaining: Decimal
    usage_percentage: Decimal


class BudgetPerformanceResponse(BaseModel):
    period: str
    items: list[BudgetPerformanceItem]
