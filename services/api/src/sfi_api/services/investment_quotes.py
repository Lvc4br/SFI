"""Application service for safely persisting provider quote observations."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.models.debt_goal_patrimony import PatrimonyItem
from sfi_api.models.investment import InvestmentPosition
from sfi_api.models.investment_instrument_mapping import InvestmentInstrumentMapping
from sfi_api.models.investment_quote_observation import InvestmentQuoteObservation
from sfi_api.quote_adapters import QuoteObservation


class QuoteObservationRejected(ValueError):
    """A normalized provider observation failed application-level validation."""


# Conservative ingestion limits; stale or unusual quotes remain auditable but never
# replace the user's current portfolio valuation automatically.
_MAX_AGE_BY_PRICE_KIND = {
    "real_time": timedelta(minutes=30),
    "delayed": timedelta(hours=48),
    "close": timedelta(days=7),
    "indicative": timedelta(hours=24),
}
_MAX_RELATIVE_PRICE_DEVIATION = Decimal("0.30")


def classify_quote_quality(
    *,
    price: Decimal,
    market_timestamp: datetime,
    collected_at: datetime,
    price_kind: str,
    current_price: Decimal,
    now: datetime,
) -> str:
    """Classify a quote without mutating existing observations or valuations."""
    if market_timestamp > now:
        return "review_required"
    age = now - market_timestamp
    if age > _MAX_AGE_BY_PRICE_KIND[price_kind]:
        return "stale"
    if current_price > 0:
        relative_deviation = abs(price - current_price) / current_price
        if relative_deviation > _MAX_RELATIVE_PRICE_DEVIATION:
            return "review_required"
    return "valid"


def _aware_utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise QuoteObservationRejected(f"{field} precisa conter fuso horário.")
    return value.astimezone(UTC)


def _digest(payload: dict[str, object]) -> str:
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


async def persist_quote_observation(
    session: AsyncSession,
    *,
    user_id: UUID,
    position_id: UUID,
    mapping_id: UUID,
    observation: QuoteObservation,
    adapter_version: str,
    source_url: str | None = None,
    now: datetime | None = None,
) -> tuple[InvestmentQuoteObservation, bool]:
    """Persist one immutable provider observation and promote only a newer valid price.

    The caller owns the transaction. Sandbox observations are deliberately rejected
    from this production portfolio store and must remain in isolated test fixtures.
    """
    current_time = _aware_utc(now or datetime.now(UTC), "now")
    market_time = _aware_utc(observation.market_timestamp, "market_timestamp")
    market_date = market_time.date()
    collected_time = _aware_utc(observation.collected_at, "collected_at")
    if observation.is_sandbox:
        raise QuoteObservationRejected("Observações sandbox não podem entrar no histórico da carteira.")
    if observation.price <= 0 or not observation.price.is_finite():
        raise QuoteObservationRejected("O preço precisa ser Decimal finito e positivo.")
    if market_time > current_time + timedelta(minutes=5):
        raise QuoteObservationRejected("O timestamp de mercado está no futuro.")
    if collected_time > current_time + timedelta(minutes=5):
        raise QuoteObservationRejected("O timestamp de coleta está no futuro.")
    if collected_time < market_time - timedelta(minutes=5):
        raise QuoteObservationRejected("O instante de coleta antecede o timestamp de mercado além da tolerância.")
    if str(observation.price_kind) not in {"real_time", "delayed", "close", "indicative"}:
        raise QuoteObservationRejected("Tipo de preço não suportado.")
    if not observation.provider_id.strip() or not observation.instrument_id.strip():
        raise QuoteObservationRejected("Provedor e instrumento externo são obrigatórios.")
    if not observation.symbol.strip() or not observation.market.strip():
        raise QuoteObservationRejected("Símbolo e mercado são obrigatórios.")
    if len(observation.symbol) > 24 or len(observation.market) > 60:
        raise QuoteObservationRejected("Símbolo ou mercado excede o tamanho suportado.")
    if len(observation.currency) != 3 or not observation.currency.isalpha() or not observation.currency.isupper():
        raise QuoteObservationRejected("Moeda deve usar código ISO de três letras maiúsculas.")
    if not adapter_version.strip() or len(adapter_version) > 40:
        raise QuoteObservationRejected("Versão do adaptador inválida.")

    position = await session.scalar(
        select(InvestmentPosition)
        .where(InvestmentPosition.id == position_id, InvestmentPosition.user_id == user_id)
        .with_for_update()
    )
    if position is None:
        raise QuoteObservationRejected("Posição não encontrada para este usuário.")
    mapping = await session.scalar(
        select(InvestmentInstrumentMapping).where(
            InvestmentInstrumentMapping.id == mapping_id,
            InvestmentInstrumentMapping.position_id == position_id,
            InvestmentInstrumentMapping.user_id == user_id,
            InvestmentInstrumentMapping.status == "confirmed",
        )
    )
    if mapping is None:
        raise QuoteObservationRejected("É necessário um mapeamento confirmado para este usuário e posição.")
    if (
        mapping.provider != observation.provider_id
        or mapping.provider_instrument_id != observation.instrument_id
        or mapping.symbol.upper() != observation.symbol.upper()
        or mapping.market.upper() != observation.market.upper()
        or mapping.currency != observation.currency
        or mapping.asset_type != position.asset_type
        or mapping.currency != position.currency
        or (position.symbol and position.symbol.upper() != observation.symbol.upper())
        or (position.market and position.market.upper() != observation.market.upper())
    ):
        raise QuoteObservationRejected("Os metadados da cotação não correspondem ao instrumento confirmado.")

    identity = {
        "provider": mapping.provider,
        "instrument_id": mapping.provider_instrument_id,
        "market_timestamp": market_time.isoformat(),
        "price_kind": str(observation.price_kind),
        "currency": observation.currency,
    }
    idempotency_key = _digest(identity)
    payload = {
        **identity,
        "position_id": str(position_id),
        "price": str(observation.price),
        "symbol": observation.symbol.upper(),
        "market": observation.market.upper(),
        "collected_at": collected_time.isoformat(),
        "adapter_version": adapter_version,
        "source_url": source_url,
    }
    request_hash = _digest(payload)
    existing = await session.scalar(
        select(InvestmentQuoteObservation).where(
            InvestmentQuoteObservation.user_id == user_id,
            InvestmentQuoteObservation.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise QuoteObservationRejected("A mesma identidade de cotação chegou com conteúdo divergente.")
        return existing, False

    quality = classify_quote_quality(
        price=observation.price,
        market_timestamp=market_time,
        collected_at=collected_time,
        price_kind=str(observation.price_kind),
        current_price=position.current_price_unit,
        now=current_time,
    )
    record = InvestmentQuoteObservation(
        user_id=user_id,
        position_id=position.id,
        instrument_mapping_id=mapping.id,
        provider=mapping.provider,
        provider_instrument_id=mapping.provider_instrument_id,
        symbol=observation.symbol.upper(),
        market=observation.market.upper(),
        asset_type=position.asset_type,
        currency=observation.currency,
        unit_price=observation.price,
        market_timestamp=market_time,
        collected_at=collected_time,
        price_kind=str(observation.price_kind),
        adapter_version=adapter_version,
        source_url=source_url,
        quality=quality,
        is_sandbox=False,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )
    session.add(record)
    await session.flush()

    # A manual valuation remains authoritative for the same market date.
    if quality == "valid" and market_date > position.price_date:
        patrimony_item = await session.scalar(
            select(PatrimonyItem)
            .where(
                PatrimonyItem.id == position.patrimony_item_id,
                PatrimonyItem.user_id == user_id,
            )
            .with_for_update()
        )
        if patrimony_item is None:
            raise QuoteObservationRejected("O vínculo patrimonial da posição não está disponível.")
        position.current_price_unit = observation.price
        position.price_date = market_date
        position.price_source = f"{mapping.provider}:{observation.price_kind}"
        position.price_source_url = source_url
        position.updated_at = current_time
        patrimony_item.current_value = (position.quantity * observation.price).quantize(Decimal("0.01"))
        patrimony_item.valuation_date = market_date
        patrimony_item.updated_at = current_time

    return record, True
