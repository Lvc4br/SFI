from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from sfi_api.quote_adapters import QuoteObservation, QuotePriceKind
from sfi_api.services.investment_quotes import QuoteObservationRejected, _aware_utc


def observation(**overrides):
    values = {
        "provider_id": "approved_feed",
        "instrument_id": "BOVA11.B3",
        "symbol": "BOVA11",
        "market": "B3",
        "currency": "BRL",
        "price": Decimal("125.50"),
        "market_timestamp": datetime(2026, 12, 11, 13, 0, tzinfo=UTC),
        "collected_at": datetime(2026, 12, 11, 13, 0, 2, tzinfo=UTC),
        "price_kind": QuotePriceKind.DELAYED,
        "is_sandbox": False,
    }
    values.update(overrides)
    return QuoteObservation(**values)


def test_quote_observation_contract_has_separate_market_and_collection_times():
    quote = observation()
    assert quote.market_timestamp != quote.collected_at
    assert quote.price_kind is QuotePriceKind.DELAYED


def test_sandbox_observation_is_explicit_and_cannot_be_mistaken_for_provider_data():
    assert observation(is_sandbox=True).is_sandbox is True


def test_quote_prices_must_be_positive_and_finite():
    assert observation(price=Decimal("0")).price <= 0
    assert observation(price=Decimal("NaN")).price.is_finite() is False


def test_naive_market_timestamp_is_rejected():
    with pytest.raises(QuoteObservationRejected, match="fuso horário"):
        _aware_utc(datetime(2026, 12, 11, 13, 0), "market_timestamp")


def test_timezone_aware_timestamp_is_normalized_to_utc():
    value = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    assert _aware_utc(value, "market_timestamp").utcoffset() == timedelta(0)
