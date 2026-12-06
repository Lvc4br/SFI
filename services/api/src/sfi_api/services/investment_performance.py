from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import exp, expm1, isfinite, log


@dataclass(frozen=True)
class CashFlow:
    occurred_on: date
    amount: Decimal


@dataclass(frozen=True)
class XirrResult:
    rate_percent: Decimal | None
    status: str


def calculate_xirr(cashflows: Iterable[CashFlow]) -> XirrResult:
    flows = [flow for flow in cashflows if flow.amount != 0]
    if not any(flow.amount < 0 for flow in flows) or not any(flow.amount > 0 for flow in flows):
        return XirrResult(None, "insufficient_cashflows")
    first_date = min(flow.occurred_on for flow in flows)
    last_date = max(flow.occurred_on for flow in flows)
    if first_date == last_date:
        return XirrResult(None, "insufficient_period")

    normalized = [
        (flow.amount, (flow.occurred_on - first_date).days / 365.0)
        for flow in flows
    ]

    def npv(log_rate: float) -> float:
        exponents = [-log_rate * years for _, years in normalized]
        scale = max(exponents)
        return sum(
            float(amount) * exp(exponent - scale)
            for (amount, _), exponent in zip(normalized, exponents, strict=True)
        )

    lower = log(0.0001)
    upper = log(1_000_001.0)
    steps = 1200
    roots: list[float] = []
    previous_x = lower
    previous_value = npv(previous_x)
    for index in range(1, steps + 1):
        current_x = lower + (upper - lower) * index / steps
        current_value = npv(current_x)
        if previous_value == 0.0:
            roots.append(previous_x)
        elif current_value == 0.0:
            roots.append(current_x)
        elif (previous_value < 0 < current_value) or (current_value < 0 < previous_value):
            left, right = previous_x, current_x
            left_value = previous_value
            for _ in range(120):
                midpoint = (left + right) / 2
                midpoint_value = npv(midpoint)
                if abs(midpoint_value) < 1e-10 or right - left < 1e-12:
                    left = right = midpoint
                    break
                if (left_value < 0 < midpoint_value) or (midpoint_value < 0 < left_value):
                    right = midpoint
                else:
                    left = midpoint
                    left_value = midpoint_value
            roots.append((left + right) / 2)
        previous_x = current_x
        previous_value = current_value

    unique_roots: list[float] = []
    for root in roots:
        if not any(abs(root - known) < 1e-6 for known in unique_roots):
            unique_roots.append(root)
    if not unique_roots:
        return XirrResult(None, "no_root")
    if len(unique_roots) > 1:
        return XirrResult(None, "multiple_roots")
    rate = expm1(unique_roots[0]) * 100
    if not isfinite(rate):
        return XirrResult(None, "non_convergent")
    return XirrResult(Decimal(str(rate)).quantize(Decimal("0.0001")), "calculated")


def month_key(value: date) -> tuple[int, int]:
    return value.year, value.month


def next_month(value: tuple[int, int]) -> tuple[int, int]:
    year, month = value
    return (year + 1, 1) if month == 12 else (year, month + 1)


def build_ipca_factors(
    observations: Iterable[tuple[date, Decimal]],
    start_month: tuple[int, int],
    end_month: tuple[int, int],
) -> dict[tuple[int, int], Decimal] | None:
    if end_month <= start_month:
        return None
    rates = {month_key(observation_date): value for observation_date, value in observations}
    factors: dict[tuple[int, int], Decimal] = {start_month: Decimal("1")}
    current = start_month
    factor = Decimal("1")
    while current < end_month:
        current = next_month(current)
        monthly_rate = rates.get(current)
        if monthly_rate is None or monthly_rate <= Decimal("-100"):
            return None
        factor *= Decimal("1") + monthly_rate / Decimal("100")
        factors[current] = factor
    return factors


def deflate_cashflows(
    cashflows: Iterable[CashFlow],
    factors: dict[tuple[int, int], Decimal],
) -> list[CashFlow] | None:
    result: list[CashFlow] = []
    for flow in cashflows:
        factor = factors.get(month_key(flow.occurred_on))
        if factor is None or factor <= 0:
            return None
        result.append(CashFlow(flow.occurred_on, flow.amount / factor))
    return result
