import asyncio
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from sfi_api.quote_adapters import QuoteObservation, QuotePriceKind
from sfi_api.services.investment_quotes import (
    QuoteObservationRejected,
    _aware_utc,
    classify_quote_quality,
    persist_quote_observation,
)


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



def test_persisting_valid_external_quote_never_changes_manual_portfolio_valuation():
    user_id = uuid4()
    position_id = uuid4()
    mapping_id = uuid4()
    original_price = Decimal("125.00")
    original_price_date = date(2026, 12, 10)
    original_source = "manual"
    original_source_url = None
    original_value = Decimal("250.00")
    original_valuation_date = original_price_date
    original_position_updated_at = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    original_item_updated_at = original_position_updated_at

    position = SimpleNamespace(
        id=position_id,
        user_id=user_id,
        current_price_unit=original_price,
        price_date=original_price_date,
        price_source=original_source,
        price_source_url=original_source_url,
        updated_at=original_position_updated_at,
        quantity=Decimal("2"),
        asset_type="etf",
        currency="BRL",
        symbol="BOVA11",
        market="B3",
    )
    mapping = SimpleNamespace(
        id=mapping_id,
        provider="approved_feed",
        provider_instrument_id="BOVA11.B3",
        symbol="BOVA11",
        market="B3",
        currency="BRL",
        asset_type="etf",
        status="confirmed",
    )
    session = MagicMock()
    session.scalar = AsyncMock(side_effect=[position, mapping, None])
    session.flush = AsyncMock()
    session.add = MagicMock()
    quote = observation(
        market_timestamp=datetime(2026, 12, 11, 13, 0, tzinfo=UTC),
        collected_at=datetime(2026, 12, 11, 13, 0, 2, tzinfo=UTC),
    )

    async def persist():
        return await persist_quote_observation(
            session,
            user_id=user_id,
            position_id=position_id,
            mapping_id=mapping_id,
            observation=quote,
            adapter_version="1.0.0",
            now=datetime(2026, 12, 11, 14, 0, tzinfo=UTC),
        )

    record, created = asyncio.run(persist())

    assert created is True
    assert record.quality == "valid"
    assert session.add.call_count == 1
    session.flush.assert_awaited_once()
    assert session.scalar.await_count == 3
    assert position.current_price_unit == original_price
    assert position.price_date == original_price_date
    assert position.price_source == original_source
    assert position.price_source_url == original_source_url
    assert position.updated_at == original_position_updated_at
    assert original_value == Decimal("250.00")
    assert original_valuation_date == original_price_date
    assert original_item_updated_at == original_position_updated_at
