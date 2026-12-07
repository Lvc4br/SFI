"""Provider-neutral quote adapter foundation.

This module intentionally contains no network client, credentials, persistence, or
portfolio integration. The sandbox adapter is deterministic test data only.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Protocol


class QuoteAdapterMode(StrEnum):
    DISABLED = "disabled"
    SANDBOX = "sandbox"
    ENABLED = "enabled"


class QuotePriceKind(StrEnum):
    REAL_TIME = "real_time"
    DELAYED = "delayed"
    CLOSE = "close"
    INDICATIVE = "indicative"


@dataclass(frozen=True, slots=True)
class QuoteRequest:
    instrument_id: str
    symbol: str
    market: str
    currency: str


@dataclass(frozen=True, slots=True)
class QuoteObservation:
    provider_id: str
    instrument_id: str
    symbol: str
    market: str
    currency: str
    price: Decimal
    market_timestamp: datetime
    collected_at: datetime
    price_kind: QuotePriceKind
    is_sandbox: bool


class QuoteAdapter(Protocol):
    provider_id: str

    async def fetch_quote(self, request: QuoteRequest) -> QuoteObservation: ...


class QuoteAdapterUnavailable(RuntimeError):
    """Raised when quote adapters are disabled or not approved for use."""


class DeterministicSandboxQuoteAdapter:
    """Returns explicit fixture prices; never contacts an external service."""

    provider_id = "deterministic-sandbox"

    def __init__(self, fixtures: dict[str, Decimal] | None = None) -> None:
        self._fixtures = fixtures or {"BOVA11": Decimal("125.50")}

    async def fetch_quote(self, request: QuoteRequest) -> QuoteObservation:
        if request.symbol not in self._fixtures:
            raise QuoteAdapterUnavailable("No sandbox fixture exists for this symbol.")
        now = datetime.now(UTC)
        return QuoteObservation(
            provider_id=self.provider_id,
            instrument_id=request.instrument_id,
            symbol=request.symbol,
            market=request.market,
            currency=request.currency,
            price=self._fixtures[request.symbol],
            market_timestamp=now,
            collected_at=now,
            price_kind=QuotePriceKind.INDICATIVE,
            is_sandbox=True,
        )


def build_quote_adapter(
    mode: QuoteAdapterMode | str,
    *,
    environment: str,
) -> QuoteAdapter | None:
    """Build only the explicitly permitted adapter for the selected mode."""
    try:
        selected_mode = QuoteAdapterMode(mode)
    except ValueError as exc:
        raise ValueError("Quote adapter mode must be disabled, sandbox, or enabled.") from exc

    normalized_environment = environment.strip().lower()
    if selected_mode is QuoteAdapterMode.DISABLED:
        return None
    if selected_mode is QuoteAdapterMode.SANDBOX:
        return DeterministicSandboxQuoteAdapter()
    if normalized_environment == "production":
        raise QuoteAdapterUnavailable(
            "Production quote adapters are blocked until a provider is formally approved."
        )
    raise QuoteAdapterUnavailable(
        "No production quote provider is approved; enabled mode has no registered adapter."
    )


def is_quote_eligible_for_portfolio(
    observation: QuoteObservation,
    *,
    environment: str,
    allow_sandbox: bool = False,
) -> bool:
    """Fail closed: sandbox observations can never become portfolio valuations."""
    if observation.price <= 0:
        return False
    if observation.market_timestamp.tzinfo is None or observation.collected_at.tzinfo is None:
        return False
    if observation.is_sandbox:
        return normalized_environment(environment) != "production" and allow_sandbox
    return False


def normalized_environment(environment: str) -> str:
    return environment.strip().lower()
