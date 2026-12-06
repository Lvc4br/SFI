from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from sfi_api.services.economic_indicators import parse_bcb_series


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_parse_bcb_series_normalizes_decimal_and_sorts_dates() -> None:
    rows = parse_bcb_series(
        [
            {"data": "02/12/2026", "valor": "13,75"},
            {"data": "01/12/2026", "valor": "13.50"},
        ]
    )
    assert rows == [
        (date(2026, 12, 1), Decimal("13.50")),
        (date(2026, 12, 2), Decimal("13.75")),
    ]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        [{"data": "2026-12-01", "valor": "1.0"}],
        [{"data": "01/12/2026", "valor": "NaN"}],
        [{"data": "01/12/2026", "valor": "Infinity"}],
        [{"data": "01/12/2026", "valor": "9999999999999"}],
        ["invalid-row"],
    ],
)
def test_parse_bcb_series_rejects_invalid_payloads(payload) -> None:
    with pytest.raises(ValueError):
        parse_bcb_series(payload)


def test_economic_indicators_require_authentication_and_list_definitions(
    test_client: TestClient,
) -> None:
    unauthorized = test_client.get("/api/v1/economy/indicators")
    assert unauthorized.status_code == 401

    headers = register(test_client, "economy-list@example.com")
    response = test_client.get("/api/v1/economy/indicators", headers=headers)
    assert response.status_code == 200
    assert [item["code"] for item in response.json()] == ["selic", "ipca", "igpm"]
    assert all(item["latest"] is None for item in response.json())
    assert all("api.bcb.gov.br" in item["source_url"] for item in response.json())


def test_economic_indicator_refresh_persists_series_and_uses_cache(
    test_client: TestClient, monkeypatch,
) -> None:
    headers = register(test_client, "economy-refresh@example.com")
    calls = []

    async def fake_fetch(definition, limit):
        calls.append((definition.code, limit))
        return [
            (date(2026, 12, 1), Decimal("13.50")),
            (date(2026, 12, 2), Decimal("13.75")),
        ]

    monkeypatch.setattr("sfi_api.routers.economy.fetch_bcb_series", fake_fetch)

    refreshed = test_client.post(
        "/api/v1/economy/indicators/selic/refresh?limit=2",
        headers=headers,
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["refreshed"] is True
    assert refreshed.json()["updated_observations"] == 2
    assert refreshed.json()["latest"]["observation_date"] == "2026-12-02"
    assert calls == [("selic", 2)]

    series = test_client.get(
        "/api/v1/economy/indicators/selic/series?limit=2",
        headers=headers,
    )
    assert series.status_code == 200
    assert [row["observation_date"] for row in series.json()] == [
        "2026-12-02",
        "2026-12-01",
    ]
    assert Decimal(series.json()[0]["value"]) == Decimal("13.75")
    assert "ultimos/2" in series.json()[0]["source_url"]

    cached = test_client.post(
        "/api/v1/economy/indicators/selic/refresh?limit=2",
        headers=headers,
    )
    assert cached.status_code == 200
    assert cached.json()["refreshed"] is False
    assert cached.json()["updated_observations"] == 0
    assert calls == [("selic", 2)]


def test_economic_indicator_refresh_reports_upstream_failures(
    test_client: TestClient, monkeypatch,
) -> None:
    headers = register(test_client, "economy-failure@example.com")

    async def fail_fetch(definition, limit):
        raise RuntimeError("upstream unavailable")

    monkeypatch.setattr("sfi_api.routers.economy.fetch_bcb_series", fail_fetch)
    failed = test_client.post(
        "/api/v1/economy/indicators/ipca/refresh",
        headers=headers,
    )
    assert failed.status_code == 502

    async def empty_fetch(definition, limit):
        return []

    monkeypatch.setattr("sfi_api.routers.economy.fetch_bcb_series", empty_fetch)
    empty = test_client.post(
        "/api/v1/economy/indicators/ipca/refresh",
        headers=headers,
    )
    assert empty.status_code == 502

    unknown = test_client.post(
        "/api/v1/economy/indicators/not-real/refresh",
        headers=headers,
    )
    assert unknown.status_code == 404

    invalid_limit = test_client.post(
        "/api/v1/economy/indicators/ipca/refresh?limit=501",
        headers=headers,
    )
    assert invalid_limit.status_code == 422
