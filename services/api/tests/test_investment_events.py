# ruff: noqa: E501
from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_position(test_client: TestClient, headers: dict[str, str]) -> dict:
    response = test_client.post(
        "/api/v1/wealth/investments",
        headers=headers,
        json={
            "name": "ETF de teste",
            "symbol": "BOVA11",
            "asset_type": "etf",
            "currency": "BRL",
            "quantity": "10.00000000",
            "tracking_start_date": "2026-12-04",
            "average_cost_unit": "20.00000000",
            "current_price_unit": "25.00000000",
            "price_date": "2026-12-04",
            "price_source": "Preço manual",
            "idempotency_key": "investment-event-position-create-001",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_purchase_updates_quantity_and_weighted_average_cost(test_client: TestClient) -> None:
    headers = register(test_client, "investment-purchase-event@example.com")
    position = create_position(test_client, headers)

    response = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "2.00000000",
            "unit_price": "30.00000000",
            "fees": "2.00",
            "occurred_at": "2026-12-05T12:00:00-03:00",
            "source": "Compra informada manualmente",
            "idempotency_key": "investment-purchase-event-0001",
        },
    )
    assert response.status_code == 201
    event = response.json()
    assert event["gross_amount"] == "60.00"
    assert event["net_amount"] == "62.00"
    assert event["realized_gain"] is None

    updated = test_client.get("/api/v1/wealth/investments", headers=headers).json()[0]
    assert updated["quantity"] == "12.00000000"
    assert updated["average_cost_unit"] == "21.83333333"
    assert updated["current_price_unit"] == "25.00000000"
    assert updated["market_value"] == "300.00"
    assert test_client.get("/api/v1/wealth/net-worth", headers=headers).json()["totals_by_currency"][0]["assets"] == "300.00"


def test_sale_calculates_realized_gain_and_reduces_position(test_client: TestClient) -> None:
    headers = register(test_client, "investment-sale-event@example.com")
    position = create_position(test_client, headers)
    purchase = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "2.00000000",
            "unit_price": "30.00000000",
            "fees": "2.00",
            "occurred_at": "2026-12-05T12:00:00-03:00",
            "source": "Compra",
            "idempotency_key": "investment-sale-prep-purchase-001",
        },
    )
    assert purchase.status_code == 201

    sale = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "sale",
            "quantity": "3.00000000",
            "unit_price": "35.00000000",
            "fees": "1.00",
            "taxes": "2.00",
            "occurred_at": "2026-12-06T12:00:00-03:00",
            "source": "Venda informada manualmente",
            "idempotency_key": "investment-sale-event-0001",
        },
    )
    assert sale.status_code == 201
    assert sale.json()["gross_amount"] == "105.00"
    assert sale.json()["net_amount"] == "102.00"
    assert sale.json()["realized_gain"] == "36.50"

    updated = test_client.get("/api/v1/wealth/investments", headers=headers).json()[0]
    assert updated["quantity"] == "9.00000000"
    assert updated["average_cost_unit"] == "21.83333333"
    assert updated["market_value"] == "225.00"
    assert test_client.get("/api/v1/wealth/net-worth", headers=headers).json()["totals_by_currency"][0]["assets"] == "225.00"


def test_sale_cannot_exceed_quantity_and_full_sale_closes_position(test_client: TestClient) -> None:
    headers = register(test_client, "investment-full-sale@example.com")
    position = create_position(test_client, headers)

    excessive = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "sale",
            "quantity": "10.00000001",
            "unit_price": "20.00000000",
            "occurred_at": "2026-12-05T12:00:00Z",
            "source": "Venda",
            "idempotency_key": "investment-sale-excess-0001",
        },
    )
    assert excessive.status_code == 422

    full_sale = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "sale",
            "quantity": "10.00000000",
            "unit_price": "18.00000000",
            "occurred_at": "2026-12-05T12:00:00Z",
            "source": "Venda total",
            "idempotency_key": "investment-sale-full-0001",
        },
    )
    assert full_sale.status_code == 201
    updated = test_client.get("/api/v1/wealth/investments", headers=headers).json()[0]
    assert updated["quantity"] == "0E-8"
    assert updated["market_value"] == "0.00"
    assert test_client.get("/api/v1/wealth/net-worth", headers=headers).json()["totals_by_currency"][0]["assets"] == "0.00"


def test_dividend_records_net_income_without_changing_position(test_client: TestClient) -> None:
    headers = register(test_client, "investment-dividend-event@example.com")
    position = create_position(test_client, headers)

    response = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "dividend",
            "gross_amount": "15.00",
            "taxes": "2.00",
            "occurred_at": "2026-12-05T12:00:00-03:00",
            "source": "Provento informado manualmente",
            "idempotency_key": "investment-dividend-event-0001",
        },
    )
    assert response.status_code == 201
    assert response.json()["net_amount"] == "13.00"
    assert response.json()["quantity"] is None
    assert response.json()["realized_gain"] is None

    updated = test_client.get("/api/v1/wealth/investments", headers=headers).json()[0]
    assert updated["quantity"] == "10.00000000"
    assert updated["average_cost_unit"] == "20.00000000"
    assert updated["current_price_unit"] == "25.00000000"


def test_event_idempotency_and_history(test_client: TestClient) -> None:
    headers = register(test_client, "investment-event-idempotency@example.com")
    position = create_position(test_client, headers)
    payload = {
        "event_type": "dividend",
        "gross_amount": "10.00",
        "occurred_at": "2026-12-05T12:00:00Z",
        "source": "Provento",
        "idempotency_key": "investment-event-idempotency-001",
    }
    first = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json=payload,
    )
    retry = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json=payload,
    )
    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]

    changed = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={**payload, "gross_amount": "11.00"},
    )
    assert changed.status_code == 409

    history = test_client.get(
        f"/api/v1/wealth/investments/{position['id']}/events?limit=20",
        headers=headers,
    )
    assert history.status_code == 200
    assert len(history.json()) == 1


def test_event_can_link_existing_matching_transaction_without_creating_another(test_client: TestClient) -> None:
    headers = register(test_client, "investment-event-transaction-link@example.com")
    account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking"},
    )
    assert account.status_code == 201
    transaction = test_client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "62.00",
            "description": "Compra de ETF",
            "idempotency_key": "investment-linked-transaction-001",
            "occurred_at": "2026-12-05T12:00:00Z",
        },
    )
    assert transaction.status_code == 201

    position = create_position(test_client, headers)
    event = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "2.00000000",
            "unit_price": "30.00000000",
            "fees": "2.00",
            "occurred_at": "2026-12-05T12:00:00Z",
            "source": "Compra com transação existente",
            "transaction_id": transaction.json()["id"],
            "idempotency_key": "investment-linked-purchase-001",
        },
    )
    assert event.status_code == 201
    assert event.json()["transaction_id"] == transaction.json()["id"]
    transactions = test_client.get("/api/v1/finance/transactions?limit=200", headers=headers)
    assert transactions.status_code == 200
    assert len(transactions.json()) == 1


def test_event_rejects_mismatched_or_reused_transaction(test_client: TestClient) -> None:
    headers = register(test_client, "investment-event-transaction-mismatch@example.com")
    account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking"},
    )
    transaction = test_client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "61.00",
            "description": "Compra de ETF",
            "idempotency_key": "investment-linked-transaction-002",
            "occurred_at": "2026-12-05T12:00:00Z",
        },
    )
    position = create_position(test_client, headers)
    mismatched = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "2.00000000",
            "unit_price": "30.00000000",
            "fees": "2.00",
            "occurred_at": "2026-12-05T12:00:00Z",
            "source": "Compra",
            "transaction_id": transaction.json()["id"],
            "idempotency_key": "investment-linked-purchase-002",
        },
    )
    assert mismatched.status_code == 422

    matching = test_client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "62.00",
            "description": "Compra correspondente",
            "idempotency_key": "investment-linked-transaction-003",
            "occurred_at": "2026-12-05T12:00:00Z",
        },
    )
    linked = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "2.00000000",
            "unit_price": "30.00000000",
            "fees": "2.00",
            "occurred_at": "2026-12-05T12:00:00Z",
            "source": "Compra",
            "transaction_id": matching.json()["id"],
            "idempotency_key": "investment-linked-purchase-003",
        },
    )
    assert linked.status_code == 201
    duplicate = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=headers,
        json={
            "event_type": "purchase",
            "quantity": "1.00000000",
            "unit_price": "62.00",
            "occurred_at": "2026-12-05T12:00:00Z",
            "source": "Compra duplicada",
            "transaction_id": matching.json()["id"],
            "idempotency_key": "investment-linked-purchase-004",
        },
    )
    assert duplicate.status_code == 409


def test_event_history_is_isolated_by_user(test_client: TestClient) -> None:
    owner = register(test_client, "investment-event-owner@example.com")
    other = register(test_client, "investment-event-other@example.com")
    position = create_position(test_client, owner)
    event = test_client.post(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=owner,
        json={
            "event_type": "interest",
            "gross_amount": "8.00",
            "occurred_at": "2026-12-05T12:00:00Z",
            "source": "Juros",
            "idempotency_key": "investment-event-owner-interest-001",
        },
    )
    assert event.status_code == 201
    hidden = test_client.get(
        f"/api/v1/wealth/investments/{position['id']}/events",
        headers=other,
    )
    assert hidden.status_code == 404
