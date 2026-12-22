# ruff: noqa: E501
from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_account(test_client: TestClient, headers: dict[str, str], name: str) -> str:
    response = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": name, "account_type": "checking", "opening_balance": "1000.00"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_debt_payments_reduce_balance_and_create_one_expense(test_client: TestClient) -> None:
    headers = register(test_client, "wealth-debt@example.com")
    account_id = create_account(test_client, headers, "Conta corrente")
    debt = test_client.post(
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
    first = test_client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json=payment_payload,
    )
    assert first.status_code == 201
    assert test_client.get("/api/v1/wealth/debts", headers=headers).json()[0]["current_balance"] == "150.00"
    retry = test_client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json=payment_payload,
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]

    final_payment = test_client.post(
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
    debt_state = test_client.get("/api/v1/wealth/debts", headers=headers).json()[0]
    assert debt_state["current_balance"] == "0.00"
    assert debt_state["status"] == "paid"

    transactions = test_client.get(
        "/api/v1/finance/transactions/page?limit=100&offset=0",
        headers=headers,
    ).json()["items"]
    debt_expenses = [item for item in transactions if item["description"].startswith("Pagamento de dívida:")]
    assert len(debt_expenses) == 2
    assert sum(float(item["amount"]) for item in debt_expenses) == 200.0


def test_savings_goals_and_patrimony_net_worth_are_tenant_scoped(test_client: TestClient) -> None:
    owner = register(test_client, "wealth-owner@example.com")
    other = register(test_client, "wealth-other@example.com")
    goal = test_client.post(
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
    first = test_client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=owner,
        json=contribution,
    )
    assert first.status_code == 201
    retry = test_client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=owner,
        json=contribution,
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]
    second = test_client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=owner,
        json={
            "amount": "2000.00",
            "occurred_at": "2026-11-21T12:00:00-03:00",
            "idempotency_key": "wealth-goal-contribution-002",
        },
    )
    assert second.status_code == 201
    goal_state = test_client.get("/api/v1/wealth/goals", headers=owner).json()[0]
    assert goal_state["current_amount"] == "3000.00"
    assert goal_state["status"] == "completed"

    debt = test_client.post(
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

    asset = test_client.post(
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
    liability = test_client.post(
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

    net_worth = test_client.get("/api/v1/wealth/net-worth", headers=owner)
    assert net_worth.status_code == 200
    brl = net_worth.json()["totals_by_currency"][0]
    assert brl["assets"] == "50000.00"
    assert brl["debts"] == "5000.00"
    assert brl["liabilities"] == "15000.00"
    assert brl["net_worth"] == "35000.00"

    assert test_client.get("/api/v1/wealth/goals", headers=other).json() == []
    assert test_client.get("/api/v1/wealth/patrimony", headers=other).json() == []
    assert test_client.get("/api/v1/wealth/net-worth", headers=other).json()["totals_by_currency"] == []



def test_reversing_debt_payment_restores_outstanding_balance(test_client: TestClient) -> None:
    headers = register(test_client, "wealth-debt-reversal@example.com")
    account_id = create_account(test_client, headers, "Conta corrente")
    debt = test_client.post(
        "/api/v1/wealth/debts",
        headers=headers,
        json={
            "name": "Dívida reversível",
            "debt_type": "personal_loan",
            "original_amount": "300.00",
            "currency": "BRL",
            "start_date": "2026-11-01",
        },
    )
    assert debt.status_code == 201
    debt_id = debt.json()["id"]
    payload = {
        "account_id": account_id,
        "amount": "75.00",
        "paid_at": "2026-11-20T12:00:00-03:00",
        "idempotency_key": "wealth-debt-reversal-pay-001",
    }
    payment = test_client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json=payload,
    )
    assert payment.status_code == 201
    assert payment.json()["reversed_at"] is None
    reversal = test_client.post(
        f"/api/v1/finance/transactions/{payment.json()['transaction_id']}/reverse",
        headers=headers,
        params={"idempotency_key": "wealth-debt-reversal-001"},
    )
    assert reversal.status_code == 201

    current = test_client.get("/api/v1/wealth/debts", headers=headers).json()[0]
    assert current["current_balance"] == "300.00"
    assert current["status"] == "active"

    retry = test_client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json=payload,
    )
    assert retry.status_code == 200
    assert retry.json()["reversed_at"] is not None
    unchanged = test_client.get("/api/v1/wealth/debts", headers=headers).json()[0]
    assert unchanged["current_balance"] == "300.00"


def test_net_worth_includes_cash_accounts_and_credit_card_liability(test_client: TestClient) -> None:
    headers = register(test_client, "wealth-net-worth-accounts@example.com")
    cash = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta corrente", "account_type": "checking", "opening_balance": "1000.00"},
    )
    credit = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Cartão", "account_type": "credit"},
    )
    assert cash.status_code == credit.status_code == 201
    card = test_client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": credit.json()["id"],
            "name": "Cartão principal",
            "credit_limit": "2000.00",
            "closing_day": 25,
            "due_day": 5,
        },
    )
    assert card.status_code == 201
    purchase = test_client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/purchases",
        headers=headers,
        json={
            "description": "Compra no crédito",
            "amount": "250.00",
            "installments_count": 1,
            "idempotency_key": "wealth-net-worth-card-purchase-001",
        },
    )
    assert purchase.status_code == 201
    response = test_client.get("/api/v1/wealth/net-worth", headers=headers)
    assert response.status_code == 200
    brl = response.json()["totals_by_currency"][0]
    assert brl["assets"] == "1000.00"
    assert brl["liabilities"] == "250.00"
    assert brl["debts"] == "0.00"
    assert brl["net_worth"] == "750.00"


def test_existing_debt_can_start_with_lower_current_balance(test_client: TestClient) -> None:
    headers = register(test_client, "wealth-existing-debt@example.com")
    debt = test_client.post(
        "/api/v1/wealth/debts",
        headers=headers,
        json={
            "name": "Financiamento em andamento",
            "debt_type": "vehicle",
            "original_amount": "10000.00",
            "current_balance": "7250.50",
            "currency": "BRL",
            "start_date": "2026-01-01",
        },
    )
    assert debt.status_code == 201
    assert debt.json()["original_amount"] == "10000.00"
    assert debt.json()["current_balance"] == "7250.50"

    invalid = test_client.post(
        "/api/v1/wealth/debts",
        headers=headers,
        json={
            "name": "Saldo inválido",
            "debt_type": "other",
            "original_amount": "100.00",
            "current_balance": "101.00",
            "start_date": "2026-01-01",
        },
    )
    assert invalid.status_code == 422


def test_savings_goal_cannot_link_to_credit_account(test_client: TestClient) -> None:
    headers = register(test_client, "wealth-goal-credit-account@example.com")
    account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Cartão", "account_type": "credit"},
    )
    assert account.status_code == 201
    response = test_client.post(
        "/api/v1/wealth/goals",
        headers=headers,
        json={
            "name": "Reserva",
            "target_amount": "1000.00",
            "currency": "BRL",
            "target_account_id": account.json()["id"],
        },
    )
    assert response.status_code == 422



def test_wealth_idempotency_keys_reject_changed_payloads(test_client: TestClient) -> None:
    headers = register(test_client, "wealth-idempotency-conflict@example.com")
    account_id = create_account(test_client, headers, "Conta de idempotência")

    debt = test_client.post(
        "/api/v1/wealth/debts",
        headers=headers,
        json={
            "name": "Dívida para conflito",
            "debt_type": "personal_loan",
            "original_amount": "200.00",
            "currency": "BRL",
            "start_date": "2026-11-01",
        },
    )
    assert debt.status_code == 201
    debt_id = debt.json()["id"]
    debt_payload = {
        "account_id": account_id,
        "amount": "50.00",
        "paid_at": "2026-11-20T12:00:00-03:00",
        "idempotency_key": "wealth-debt-conflict-001",
    }
    first_payment = test_client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json=debt_payload,
    )
    assert first_payment.status_code == 201
    changed_payment = test_client.post(
        f"/api/v1/wealth/debts/{debt_id}/payments",
        headers=headers,
        json={**debt_payload, "amount": "75.00"},
    )
    assert changed_payment.status_code == 409
    assert test_client.get("/api/v1/wealth/debts", headers=headers).json()[0]["current_balance"] == "150.00"

    goal = test_client.post(
        "/api/v1/wealth/goals",
        headers=headers,
        json={"name": "Meta para conflito", "target_amount": "500.00", "currency": "BRL"},
    )
    assert goal.status_code == 201
    goal_id = goal.json()["id"]
    contribution_payload = {
        "amount": "100.00",
        "occurred_at": "2026-11-20T12:00:00-03:00",
        "idempotency_key": "wealth-goal-conflict-001",
    }
    first_contribution = test_client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=headers,
        json=contribution_payload,
    )
    assert first_contribution.status_code == 201
    changed_contribution = test_client.post(
        f"/api/v1/wealth/goals/{goal_id}/contributions",
        headers=headers,
        json={**contribution_payload, "amount": "200.00"},
    )
    assert changed_contribution.status_code == 409
    assert test_client.get("/api/v1/wealth/goals", headers=headers).json()[0]["current_amount"] == "100.00"
