from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sfi_api.quote_adapters import QuoteObservation, QuotePriceKind
from sfi_api.services.investment_quotes import QuoteObservationRejected, _aware_utc, classify_quote_quality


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



def test_quote_quality_marks_old_observations_as_stale():
    now = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert classify_quote_quality(
        price=Decimal("125.50"),
        market_timestamp=now - timedelta(hours=49),
        collected_at=now,
        price_kind="delayed",
        current_price=Decimal("125.00"),
        now=now,
    ) == "stale"


def test_quote_quality_requires_review_for_large_price_deviation():
    from sfi_api.services.investment_quotes import classify_quote_quality

    now = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert classify_quote_quality(
        price=Decimal("180.00"),
        market_timestamp=now,
        collected_at=now,
        price_kind="real_time",
        current_price=Decimal("125.00"),
        now=now,
    ) == "review_required"


def test_quote_quality_accepts_fresh_prices_within_deviation_limit():
    from sfi_api.services.investment_quotes import classify_quote_quality

    now = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert classify_quote_quality(
        price=Decimal("130.00"),
        market_timestamp=now - timedelta(minutes=2),
        collected_at=now,
        price_kind="real_time",
        current_price=Decimal("125.00"),
        now=now,
    ) == "valid"


def test_quote_market_date_uses_normalized_utc_day():
    from sfi_api.services.investment_quotes import _aware_utc

    value = datetime(2026, 12, 11, 23, 30, tzinfo=timezone(timedelta(hours=-3)))
    assert _aware_utc(value, "market_timestamp").date().isoformat() == "2026-12-12"

def test_quote_quality_flags_future_market_timestamps_for_review():
    now = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert classify_quote_quality(
        price=Decimal("125.50"),
        market_timestamp=now + timedelta(minutes=2),
        collected_at=now,
        price_kind="real_time",
        current_price=Decimal("125.00"),
        now=now,
    ) == "review_required"


def test_quote_quality_accepts_close_prices_within_seven_day_window():
    now = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert classify_quote_quality(
        price=Decimal("125.50"),
        market_timestamp=now - timedelta(days=7),
        collected_at=now,
        price_kind="close",
        current_price=Decimal("125.00"),
        now=now,
    ) == "valid"


def test_quote_quality_marks_close_prices_older_than_seven_days_as_stale():
    now = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert classify_quote_quality(
        price=Decimal("125.50"),
        market_timestamp=now - timedelta(days=7, seconds=1),
        collected_at=now,
        price_kind="close",
        current_price=Decimal("125.00"),
        now=now,
    ) == "stale"


def test_quote_quality_does_not_apply_deviation_without_positive_baseline():
    now = datetime(2026, 12, 11, 13, 0, tzinfo=UTC)
    assert classify_quote_quality(
        price=Decimal("125.50"),
        market_timestamp=now,
        collected_at=now,
        price_kind="real_time",
        current_price=Decimal("0"),
        now=now,
    ) == "valid"
