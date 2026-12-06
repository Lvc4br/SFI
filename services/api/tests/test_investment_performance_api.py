from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_ipca(test_client: TestClient, headers: dict[str, str], monkeypatch) -> None:
    async def fake_fetch(definition, limit):
        _ = definition, limit
        observations = []
        year, month = 2025, 12
        for _ in range(12):
            observations.append((date(year, month, 1), Decimal("1.00000000")))
            if month == 12:
                year, month = year + 1, 1
            else:
                month += 1
        return observations

    monkeypatch.setattr("sfi_api.routers.economy.fetch_bcb_series", fake_fetch)
    response = test_client.post(
        "/api/v1/economy/indicators/ipca/refresh?limit=12",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["updated_observations"] == 12


def test_performance_calculates_nominal_and_ipca_adjusted_xirr(test_client: TestClient, monkeypatch) -> None:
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
    seed_ipca(test_client, headers, monkeypatch)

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
    income = test_client.post(
        f"/api/v1/wealth/investments/{position.json()['id']}/events",
        headers=headers,
        json={
            "event_type": "interest",
            "gross_amount": "3.00",
            "occurred_at": "2026-10-02T12:00:00Z",
            "source": "Juros",
            "idempotency_key": "investment-performance-stale-income-001",
        },
    )
    assert income.status_code == 201
    response = test_client.get(
        "/api/v1/wealth/investments/performance?as_of_date=2026-12-06",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["positions"][0]["nominal_status"] == "stale_price"
    assert response.json()["positions"][0]["nominal_xirr_percent"] is None
    detail = response.json()["positions"][0]
    assert detail["market_value_terminal"] is None
    assert detail["unrealized_gain"] is None
    assert detail["realized_gain"] == "0.00"
    assert detail["income_net"] == "3.00"
    assert detail["event_count"] == 1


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


def test_historical_performance_breakdown_ignores_future_events_and_valuations(test_client: TestClient) -> None:
    headers = register(test_client, "investment-performance-historical@example.com")
    position = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={
            "name": "Posição histórica",
            "asset_type": "stock",
            "currency": "BRL",
            "quantity": "10.00000000",
            "tracking_start_date": "2025-12-01",
            "average_cost_unit": "10.00000000",
            "current_price_unit": "99.00000000",
            "price_date": "2026-11-30",
            "price_source": "Preço futuro",
            "idempotency_key": "investment-performance-history-position-001",
        },
    )
    assert position.status_code == 201
    position_id = position.json()["id"]

    purchase = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "2.00000000",
            "unit_price": "30.00000000",
            "occurred_at": "2026-02-01T12:00:00Z",
            "source": "Compra",
            "idempotency_key": "investment-performance-history-purchase-001",
        },
    )
    sale = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/events",
        headers=headers,
        json={
            "event_type": "sale",
            "quantity": "1.00000000",
            "unit_price": "40.00000000",
            "occurred_at": "2026-03-01T12:00:00Z",
            "source": "Venda",
            "idempotency_key": "investment-performance-history-sale-001",
        },
    )
    income = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/events",
        headers=headers,
        json={
            "event_type": "dividend",
            "gross_amount": "8.00",
            "occurred_at": "2026-04-01T12:00:00Z",
            "source": "Dividendo",
            "idempotency_key": "investment-performance-history-income-001",
        },
    )
    future = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "100.00000000",
            "unit_price": "1.00000000",
            "occurred_at": "2026-07-01T12:00:00Z",
            "source": "Compra futura",
            "idempotency_key": "investment-performance-history-future-001",
        },
    )
    assert [purchase.status_code, sale.status_code, income.status_code, future.status_code] == [201, 201, 201, 201]

    valuation = test_client.post(
        f"/api/v1/wealth/investments/{position_id}/valuations",
        headers=headers,
        json={
            "unit_price": "20.00000000",
            "price_date": "2026-06-30",
            "source": "Avaliação histórica",
            "idempotency_key": "investment-performance-history-valuation-001",
        },
    )
    assert valuation.status_code == 201

    response = test_client.get(
        "/api/v1/wealth/investments/performance?as_of_date=2026-06-30",
        headers=headers,
    )
    assert response.status_code == 200
    detail = response.json()["positions"][0]
    assert detail["quantity_at_end"] == "11.00000000"
    assert detail["market_value_terminal"] == "220.00"
    assert detail["market_value_status"] == "ready"
    assert detail["cost_basis_remaining"] == "146.67"
    assert detail["unrealized_gain"] == "73.33"
    assert detail["realized_gain"] == "26.67"
    assert detail["income_net"] == "8.00"
    assert detail["event_count"] == 3
    assert detail["valuation_date"] == "2026-06-30"
