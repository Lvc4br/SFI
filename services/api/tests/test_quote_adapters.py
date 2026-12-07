from datetime import UTC, datetime
from decimal import Decimal

import pytest

from sfi_api.quote_adapters import (
    DeterministicSandboxQuoteAdapter,
    QuoteAdapterMode,
    QuoteAdapterUnavailable,
    QuotePriceKind,
    QuoteRequest,
    build_quote_adapter,
    is_quote_eligible_for_portfolio,
)


def test_disabled_mode_does_not_create_an_adapter():
    assert build_quote_adapter(QuoteAdapterMode.DISABLED, environment="development") is None


def test_sandbox_mode_uses_only_deterministic_fixture_data():
    adapter = build_quote_adapter("sandbox", environment="development")
    assert isinstance(adapter, DeterministicSandboxQuoteAdapter)


@pytest.mark.asyncio
async def test_sandbox_adapter_returns_typed_fixture_without_external_provider():
    adapter = DeterministicSandboxQuoteAdapter()
    observation = await adapter.fetch_quote(
        QuoteRequest(instrument_id="internal-1", symbol="BOVA11", market="B3", currency="BRL")
    )
    assert observation.provider_id == "deterministic-sandbox"
    assert observation.price == Decimal("125.50")
    assert observation.price_kind is QuotePriceKind.INDICATIVE
    assert observation.is_sandbox is True
    assert observation.market_timestamp.tzinfo is UTC


def test_unknown_sandbox_symbol_is_not_guessed():
    adapter = DeterministicSandboxQuoteAdapter()
    with pytest.raises(QuoteAdapterUnavailable, match="No sandbox fixture"):
        import asyncio

        asyncio.run(
            adapter.fetch_quote(
                QuoteRequest(instrument_id="internal-2", symbol="UNKNOWN", market="B3", currency="BRL")
            )
        )


def test_enabled_mode_fails_closed_until_provider_is_approved():
    with pytest.raises(QuoteAdapterUnavailable, match="No production quote provider"):
        build_quote_adapter("enabled", environment="development")


def test_production_rejects_enabled_mode():
    with pytest.raises(QuoteAdapterUnavailable, match="blocked"):
        build_quote_adapter("enabled", environment="production")


def test_sandbox_observation_never_enters_production_portfolio():
    adapter = DeterministicSandboxQuoteAdapter()
    import asyncio

    observation = asyncio.run(
        adapter.fetch_quote(
            QuoteRequest(instrument_id="internal-1", symbol="BOVA11", market="B3", currency="BRL")
        )
    )
    assert not is_quote_eligible_for_portfolio(
        observation, environment="production", allow_sandbox=True
    )
    assert not is_quote_eligible_for_portfolio(
        observation, environment="development", allow_sandbox=False
    )
    assert is_quote_eligible_for_portfolio(
        observation, environment="development", allow_sandbox=True
    )


def test_naive_timestamps_are_not_eligible():
    now = datetime.now(UTC)
    from sfi_api.quote_adapters import QuoteObservation

    observation = QuoteObservation(
        provider_id="fixture",
        instrument_id="internal-1",
        symbol="BOVA11",
        market="B3",
        currency="BRL",
        price=Decimal("1"),
        market_timestamp=now.replace(tzinfo=None),
        collected_at=now,
        price_kind=QuotePriceKind.INDICATIVE,
        is_sandbox=True,
    )
    assert not is_quote_eligible_for_portfolio(
        observation, environment="development", allow_sandbox=True
    )
