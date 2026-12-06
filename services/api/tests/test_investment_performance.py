from datetime import date
from decimal import Decimal

from sfi_api.services.investment_performance import (
    CashFlow,
    build_ipca_factors,
    calculate_xirr,
    deflate_cashflows,
)


def test_xirr_calculates_simple_annual_return() -> None:
    result = calculate_xirr(
        [
            CashFlow(date(2025, 1, 1), Decimal("-1000.00")),
            CashFlow(date(2026, 1, 1), Decimal("1100.00")),
        ]
    )
    assert result.status == "calculated"
    assert result.rate_percent == Decimal("10.0000")


def test_xirr_reports_multiple_roots_instead_of_guessing() -> None:
    result = calculate_xirr(
        [
            CashFlow(date(2025, 1, 1), Decimal("-100.00")),
            CashFlow(date(2026, 1, 1), Decimal("230.00")),
            CashFlow(date(2027, 1, 1), Decimal("-132.00")),
        ]
    )
    assert result.status == "multiple_roots"
    assert result.rate_percent is None


def test_xirr_requires_positive_and_negative_cashflows_and_time_period() -> None:
    no_positive = calculate_xirr(
        [CashFlow(date(2025, 1, 1), Decimal("-100.00"))]
    )
    same_date = calculate_xirr(
        [
            CashFlow(date(2025, 1, 1), Decimal("-100.00")),
            CashFlow(date(2025, 1, 1), Decimal("110.00")),
        ]
    )
    assert no_positive.status == "insufficient_cashflows"
    assert same_date.status == "insufficient_period"


def test_ipca_index_requires_continuous_monthly_coverage() -> None:
    observations = [
        (date(2025, 12, 1), Decimal("0.50")),
        (date(2026, 1, 1), Decimal("1.00")),
        (date(2026, 2, 1), Decimal("0.50")),
    ]
    factors = build_ipca_factors(observations, (2025, 12), (2026, 2))
    assert factors is not None
    assert factors[(2025, 12)] == Decimal("1")
    assert factors[(2026, 1)] == Decimal("1.01")
    assert factors[(2026, 2)] == Decimal("1.01505")

    missing_month = build_ipca_factors(
        [observations[0], observations[2]],
        (2025, 12),
        (2026, 2),
    )
    assert missing_month is None


def test_deflate_cashflows_uses_monthly_cumulative_ipca_factor() -> None:
    flows = [
        CashFlow(date(2025, 12, 1), Decimal("-100.00")),
        CashFlow(date(2026, 1, 15), Decimal("110.00")),
    ]
    factors = {
        (2025, 12): Decimal("1"),
        (2026, 1): Decimal("1.10"),
    }
    adjusted = deflate_cashflows(flows, factors)
    assert adjusted is not None
    assert adjusted[0].amount == Decimal("-100.00")
    assert adjusted[1].amount == Decimal("1E+2")
