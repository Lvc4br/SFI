# ruff: noqa: E501
from fastapi.testclient import TestClient


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta da corretora", "account_type": "checking", "currency": "BRL"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_investment_buy_sell_and_portfolio_valuation(client: TestClient) -> None:
    headers = register(client, "investments-owner@example.com")
    account_id = create_account(client, headers)
    asset = client.post(
        "/api/v1/investments/assets",
        headers=headers,
        json={
            "symbol": "PETR4",
            "name": "Petrobras PN",
            "asset_type": "stock",
            "currency": "BRL",
        },
    )
    assert asset.status_code == 201
    asset_id = asset.json()["id"]

    buy_payload = {
        "account_id": account_id,
        "transaction_type": "buy",
        "quantity": "10.00000000",
        "unit_price": "20.00000000",
        "fees": "2.00",
        "occurred_at": "2026-11-20T12:00:00-03:00",
        "idempotency_key": "investment-buy-petr4-0001",
    }
    buy = client.post(
        f"/api/v1/investments/assets/{asset_id}/transactions",
        headers=headers,
        json=buy_payload,
    )
    assert buy.status_code == 201
    assert buy.json()["total_amount"] == "202.00"
    buy_retry = client.post(
        f"/api/v1/investments/assets/{asset_id}/transactions",
        headers=headers,
        json=buy_payload,
    )
    assert buy_retry.status_code == 200
    assert buy_retry.json()["id"] == buy.json()["id"]

    quote = client.post(
        f"/api/v1/investments/assets/{asset_id}/quotes",
        headers=headers,
        json={"price": "25.00000000", "source": "manual", "as_of": "2026-11-29T18:00:00-03:00"},
    )
    assert quote.status_code == 201
    portfolio = client.get("/api/v1/investments/portfolio", headers=headers)
    assert portfolio.status_code == 200
    position = portfolio.json()["assets"][0]
    assert position["market_value"] == "250.0000000000000000"
    assert position["cost_basis"] == "202.0000000000000000"
    assert position["unrealized_gain"] == "48.0000000000000000"

    sell_payload = {
        "account_id": account_id,
        "transaction_type": "sell",
        "quantity": "5.00000000",
        "unit_price": "30.00000000",
        "fees": "1.00",
        "occurred_at": "2026-11-21T12:00:00-03:00",
        "idempotency_key": "investment-sell-petr4-0001",
    }
    sale = client.post(
        f"/api/v1/investments/assets/{asset_id}/transactions",
        headers=headers,
        json=sell_payload,
    )
    assert sale.status_code == 201
    assert sale.json()["total_amount"] == "149.00"
    assert sale.json()["realized_gain"] == "48.00"
    position = client.get("/api/v1/investments/assets", headers=headers).json()[0]
    assert position["quantity"] == "5.00000000"

    rejected = client.post(
        f"/api/v1/investments/assets/{asset_id}/transactions",
        headers=headers,
        json={**sell_payload, "quantity": "6.00000000", "idempotency_key": "investment-sell-petr4-0002"},
    )
    assert rejected.status_code == 422


def test_economic_indicators_are_user_scoped(client: TestClient) -> None:
    owner = register(client, "indicator-owner@example.com")
    other = register(client, "indicator-other@example.com")
    created = client.post(
        "/api/v1/economic-indicators",
        headers=owner,
        json={
            "indicator_code": "SELIC",
            "indicator_name": "Taxa Selic",
            "value": "15.00000000",
            "unit": "% a.a.",
            "reference_date": "2026-11-01",
            "source": "manual",
        },
    )
    assert created.status_code == 201
    assert client.get("/api/v1/economic-indicators", headers=other).json() == []
    listed = client.get("/api/v1/economic-indicators?indicator_code=SELIC", headers=owner)
    assert listed.status_code == 200
    assert listed.json()[0]["value"] == "15.00000000"
