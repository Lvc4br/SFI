import asyncio
from datetime import date

from fastapi.testclient import TestClient

from sfi_api.database import get_session
from sfi_api.models.economic_indicator import EconomicIndicatorObservation


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_ipca(test_client: TestClient) -> None:
    async def insert_observations():
        override = test_client.app.dependency_overrides[get_session]
        generator = override()
        session = await generator.__anext__()
        try:
            year, month = 2025, 12
            for _ in range(12):
                session.add(
                    EconomicIndicatorObservation(
                        indicator_code="ipca",
                        observation_date=date(year, month, 1),
                        value="1.00000000",
                        source_name="Banco Central do Brasil — SGS",
                        source_series_code="433",
                        source_url="https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados",
                    )
                )
                if month == 12:
                    year, month = year + 1, 1
                else:
                    month += 1
            await session.commit()
        finally:
            await generator.aclose()

    asyncio.run(insert_observations())


def test_performance_calculates_nominal_and_ipca_adjusted_xirr(test_client: TestClient) -> None:
    headers = register(test_client, "investment-performance-xirr@example.com")
    position = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={
            "name": "ETF de desempenho",
            "symbol": "TEST11",
            "asset_type": "etf",
            "currency": "BRL",
            "quantity": "10.00000000",
            "tracking_start_date": "2025-12-01",
            "average_cost_unit": "10.00000000",
            "current_price_unit": "12.00000000",
            "price_date": "2026-11-30",
            "price_source": "Preço manual",
            "idempotency_key": "investment-performance-position-001",
        },
    )
    assert position.status_code == 201
    seed_ipca(test_client)

    response = test_client.get(
        "/api/v1/wealth/investments/performance?as_of_date=2026-12-01",
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["real_as_of_date"] == "2026-11-30"
    assert len(data["positions"]) == 1
    assert data["positions"][0]["nominal_status"] == "calculated"
    assert data["positions"][0]["nominal_xirr_percent"] == "20.0000"
    assert data["positions"][0]["real_status"] == "calculated"
    assert float(data["positions"][0]["real_xirr_percent"]) < 20.0

    currency = data["by_currency"][0]
    assert currency["currency"] == "BRL"
    assert currency["nominal_status"] == "calculated"
    assert currency["real_status"] == "calculated"
    assert currency["ipca_series_code"] == "433"
    assert currency["real_as_of_date"] == "2026-11-30"


def test_performance_marks_stale_valuation_unavailable(test_client: TestClient) -> None:
    headers = register(test_client, "investment-performance-stale@example.com")
    position = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={
            "name": "Ativo sem preço recente",
            "asset_type": "other",
            "currency": "BRL",
            "quantity": "1.00000000",
            "tracking_start_date": "2025-12-01",
            "average_cost_unit": "10.00000000",
            "current_price_unit": "12.00000000",
            "price_date": "2026-10-01",
            "price_source": "Preço antigo",
            "idempotency_key": "investment-performance-stale-position-001",
        },
    )
    assert position.status_code == 201
    response = test_client.get(
        "/api/v1/wealth/investments/performance?as_of_date=2026-12-06",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["positions"][0]["nominal_status"] == "stale_price"
    assert response.json()["positions"][0]["nominal_xirr_percent"] is None


def test_event_before_tracking_start_is_rejected(test_client: TestClient) -> None:
    headers = register(test_client, "investment-performance-event-date@example.com")
    position = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={
            "name": "Ativo com data-base",
            "asset_type": "other",
            "currency": "BRL",
            "quantity": "1.00000000",
            "tracking_start_date": "2026-12-04",
            "average_cost_unit": "10.00000000",
            "current_price_unit": "12.00000000",
            "price_date": "2026-12-04",
            "price_source": "Manual",
            "idempotency_key": "investment-performance-event-date-001",
        },
    )
    assert position.status_code == 201
    event = test_client.post(
        f"/api/v1/wealth/investments/{position.json()['id']}/events",
        headers=headers,
        json={
            "event_type": "dividend",
            "gross_amount": "2.00",
            "occurred_at": "2026-12-03T12:00:00Z",
            "source": "Provento anterior à data-base",
            "idempotency_key": "investment-performance-event-date-002",
        },
    )
    assert event.status_code == 422
