# ruff: noqa: E501
from fastapi.testclient import TestClient


def register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(client: TestClient, headers: dict[str, str], name: str) -> str:
    response = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": name, "account_type": "checking", "opening_balance": "1000.00"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_debt_payments_reduce_balance_and_create_one_expense(client: TestClient) -> None:
    headers = register(client, "wealth-debt@example.com")
    account_id = create_account(client, headers, "Conta corrente")
    debt = client.post(
        "/api/v1/wealth/debts",
        headers=headers,
        json={
            "name": "Empréstimo pessoal",
            "creditor": "Banco",
            "debt_type": "personal_loan",
            "original_amount": "200.00",
            "currency": "BRL",
            "interest_rate_apr": "12.5000",
            "due_day": 15,
            "start_date": "2026-11-01",
        },
    )
    assert debt.status_code == 201
    debt_id = debt.json()["id"]
    payment_payload = {
        "account_id": account_id,
        "amount": "50.00",
        "paid_at": "2026-11-20T12:00:00-03:00",
        "idempotency_key": "wealth-debt-payment-0001",
    }
    first = client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json=payment_payload,
    )
    assert first.status_code == 201
    assert client.get("/api/v1/wealth/debts", headers=headers).json()[0]["current_balance"] == "150.00"
    retry = client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json=payment_payload,
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]

    final_payment = client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "150.00",
            "paid_at": "2026-11-21T12:00:00-03:00",
            "idempotency_key": "wealth-debt-payment-0002",
        },
    )
    assert final_payment.status_code == 201
    debt_state = client.get("/api/v1/wealth/debts", headers=headers).json()[0]
    assert debt_state["current_balance"] == "0.00"
    assert debt_state["status"] == "paid"

    transactions = client.get(
        "/api/v1/finance/transactions/page?limit=100&offset=0",
        headers=headers,
    ).json()["items"]
    debt_expenses = [item for item in transactions if item["description"].startswith("Pagamento de dívida:")]
    assert len(debt_expenses) == 2
    assert sum(float(item["amount"]) for item in debt_expenses) == 200.0


def test_savings_goals_and_patrimony_net_worth_are_tenant_scoped(client: TestClient) -> None:
    owner = register(client, "wealth-owner@example.com")
    other = register(client, "wealth-other@example.com")
    goal = client.post(
        "/api/v1/wealth/goals",
        headers=owner,
        json={
            "name": "Reserva de emergência",
            "target_amount": "3000.00",
            "currency": "BRL",
            "target_date": "2027-12-31",
        },
    )
    assert goal.status_code == 201
    goal_id = goal.json()["id"]
    contribution = {
        "amount": "1000.00",
        "occurred_at": "2026-11-20T12:00:00-03:00",
        "idempotency_key": "wealth-goal-contribution-001",
    }
    first = client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=owner,
        json=contribution,
    )
    assert first.status_code == 201
    retry = client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=owner,
        json=contribution,
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]
    second = client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=owner,
        json={
            "amount": "2000.00",
            "occurred_at": "2026-11-21T12:00:00-03:00",
            "idempotency_key": "wealth-goal-contribution-002",
        },
    )
    assert second.status_code == 201
    goal_state = client.get("/api/v1/wealth/goals", headers=owner).json()[0]
    assert goal_state["current_amount"] == "3000.00"
    assert goal_state["status"] == "completed"

    debt = client.post(
        "/api/v1/wealth/debts",
        headers=owner,
        json={
            "name": "Financiamento separado",
            "debt_type": "vehicle",
            "original_amount": "5000.00",
            "currency": "BRL",
            "start_date": "2026-11-01",
        },
    )
    assert debt.status_code == 201

    asset = client.post(
        "/api/v1/wealth/patrimony",
        headers=owner,
        json={
            "item_type": "asset",
            "name": "Veículo",
            "category": "vehicle",
            "current_value": "50000.00",
            "currency": "BRL",
            "valuation_date": "2026-11-01",
        },
    )
    liability = client.post(
        "/api/v1/wealth/patrimony",
        headers=owner,
        json={
            "item_type": "liability",
            "name": "Financiamento não cadastrado como dívida",
            "category": "other",
            "current_value": "10000.00",
            "currency": "BRL",
            "valuation_date": "2026-11-01",
        },
    )
    assert asset.status_code == 201
    assert liability.status_code == 201

    net_worth = client.get("/api/v1/wealth/net-worth", headers=owner)
    assert net_worth.status_code == 200
    brl = net_worth.json()["totals_by_currency"][0]
    assert brl["assets"] == "50000.00"
    assert brl["debts"] == "5000.00"
    assert brl["liabilities"] == "15000.00"
    assert brl["net_worth"] == "35000.00"

    assert client.get("/api/v1/wealth/goals", headers=other).json() == []
    assert client.get("/api/v1/wealth/patrimony", headers=other).json() == []
    assert client.get("/api/v1/wealth/net-worth", headers=other).json()["totals_by_currency"] == []
