from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx


@dataclass(frozen=True)
class IndicatorDefinition:
    code: str
    name: str
    description: str
    unit: str
    frequency: str
    sgs_code: int
    source_name: str = "Banco Central do Brasil — Sistema Gerenciador de Séries Temporais"


INDICATORS: dict[str, IndicatorDefinition] = {
    "selic": IndicatorDefinition(
        code="selic",
        name="Taxa Selic",
        description="Taxa Selic anualizada, série diária do Banco Central.",
        unit="% a.a.",
        frequency="Diária",
        sgs_code=432,
    ),
    "ipca": IndicatorDefinition(
        code="ipca",
        name="IPCA",
        description="Variação mensal do Índice Nacional de Preços ao Consumidor Amplo.",
        unit="% a.m.",
        frequency="Mensal",
        sgs_code=433,
    ),
    "igpm": IndicatorDefinition(
        code="igpm",
        name="IGP-M",
        description="Variação mensal do Índice Geral de Preços — Mercado.",
        unit="% a.m.",
        frequency="Mensal",
        sgs_code=189,
    ),
}

BCB_API_ROOT = "https://api.bcb.gov.br/dados/serie"
CACHE_TTL_SECONDS = 900


def indicator_source_url(definition: IndicatorDefinition, limit: int) -> str:
    return (
        f"{BCB_API_ROOT}/bcdata.sgs.{definition.sgs_code}/dados/ultimos/"
        f"{limit}?formato=json"
    )


def parse_bcb_series(payload: Any) -> list[tuple[date, Decimal]]:
    if not isinstance(payload, list):
        raise ValueError("O Banco Central retornou uma estrutura de dados inválida.")

    values: dict[date, Decimal] = {}
    for row in payload:
        if not isinstance(row, dict):
            raise ValueError("O Banco Central retornou uma observação inválida.")
        raw_date = row.get("data")
        raw_value = row.get("valor")
        if not isinstance(raw_date, str) or not isinstance(raw_value, str):
            raise ValueError("A observação do Banco Central não contém data e valor válidos.")
        try:
            observation_date = datetime.strptime(raw_date, "%d/%m/%Y").date()
            value = Decimal(raw_value.replace(",", "."))
        except (ValueError, InvalidOperation):
            raise ValueError("A observação do Banco Central contém data ou valor inválido.") from None
        if not value.is_finite():
            raise ValueError("A observação do Banco Central contém valor não finito.")
        if abs(value) > Decimal("1000000000000"):
            raise ValueError("A observação do Banco Central excede o limite numérico suportado.")
        values[observation_date] = value

    return sorted(values.items(), key=lambda item: item[0])


async def fetch_bcb_series(
    definition: IndicatorDefinition,
    limit: int,
) -> list[tuple[date, Decimal]]:
    if not 1 <= limit <= 500:
        raise ValueError("A quantidade de observações deve estar entre 1 e 500.")
    url = indicator_source_url(definition, limit)
    timeout = httpx.Timeout(8.0, connect=3.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        response = await client.get(url, headers={"Accept": "application/json"})
        response.raise_for_status()
        payload = response.json()
    return parse_bcb_series(payload)
