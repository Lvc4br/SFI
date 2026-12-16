from fastapi.testclient import TestClient


def register(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_account_balance_aggregates_ledger_and_enforces_tenant_ownership(test_client):
    token = register(test_client, "dashboard-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={
            "name": "Conta principal",
            "account_type": "checking",
            "opening_balance": "100.00",
        },
    )
    assert account.status_code == 201

    income_category = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Salário", "category_type": "income"},
    )
    expense_category = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Mercado", "category_type": "expense"},
    )
    assert income_category.status_code == 201
    assert expense_category.status_code == 201

    income = test_client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "category_id": income_category.json()["id"],
            "transaction_type": "income",
            "amount": "200.00",
            "description": "Salário",
            "idempotency_key": "dashboard-balance-income-001",
        },
    )
    expense = test_client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "category_id": expense_category.json()["id"],
            "transaction_type": "expense",
            "amount": "35.00",
            "description": "Mercado",
            "idempotency_key": "dashboard-balance-expense-001",
        },
    )
    assert income.status_code == 201
    assert expense.status_code == 201

    balance = test_client.get(
        f"/api/v1/finance/accounts/{account.json()['id']}/balance",
        headers=headers,
    )
    assert balance.status_code == 200
    assert balance.json()["opening_balance"] == "100.00"
    assert balance.json()["income_total"] == "200.00"
    assert balance.json()["expense_total"] == "35.00"
    assert balance.json()["balance"] == "265.00"
    assert balance.json()["balance_kind"] == "available_balance"

    other_headers = {
        "Authorization": f"Bearer {register(test_client, 'dashboard-other@example.com')}"
    }
    hidden_balance = test_client.get(
        f"/api/v1/finance/accounts/{account.json()['id']}/balance",
        headers=other_headers,
    )
    assert hidden_balance.status_code == 404



def test_adjusted_finance_summary_excludes_reversed_card_purchase_but_preserves_history(test_client):
    headers = {
        "Authorization": f"Bearer {register(test_client, 'dashboard-card-reversal@example.com')}"
    }
    category = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Compras devolvidas", "category_type": "expense"},
    )
    credit_account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Cartão de crédito", "account_type": "credit"},
    )
    assert category.status_code == credit_account.status_code == 201
    card = test_client.post(
        "/api/v1/credit-cards",
        headers=headers,
        json={
            "account_id": credit_account.json()["id"],
            "name": "Cartão de teste",
            "credit_limit": "3000.00",
            "closing_day": 25,
            "due_day": 5,
        },
    )
    assert card.status_code == 201

    purchase = test_client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/purchases",
        headers=headers,
        json={
            "category_id": category.json()["id"],
            "description": "Compra posteriormente devolvida",
            "amount": "80.00",
            "installments_count": 1,
            "purchased_at": "2026-11-20T12:00:00-03:00",
            "idempotency_key": "dashboard-card-reversal-purchase-001",
        },
    )
    assert purchase.status_code == 201

    reversal = test_client.post(
        f"/api/v1/credit-cards/{card.json()['id']}/purchases/{purchase.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "dashboard-card-reversal-request-001"},
        json={
            "reason": "Compra devolvida",
            "reversed_at": "2026-12-15T12:00:00-03:00",
        },
    )
    assert reversal.status_code == 201

    params = {"start_date": "2026-11-01", "end_date": "2026-12-31"}
    historical = test_client.get(
        "/api/v1/finance/summary",
        headers=headers,
        params={**params, "basis": "historical"},
    )
    adjusted = test_client.get(
        "/api/v1/finance/summary",
        headers=headers,
        params={**params, "basis": "adjusted"},
    )
    assert historical.status_code == adjusted.status_code == 200

    historical_totals = historical.json()["totals_by_currency"]
    assert len(historical_totals) == 1
    assert historical_totals[0]["expense_total"] == "80.00"
    assert historical.json()["spending_by_category"][0]["amount"] == "80.00"

    adjusted_totals = adjusted.json()["totals_by_currency"]
    assert len(adjusted_totals) == 1
    assert adjusted_totals[0]["income_total"] == "0.00"
    assert adjusted_totals[0]["expense_total"] == "0.00"
    assert adjusted_totals[0]["net_flow"] == "0.00"
    assert adjusted.json()["spending_by_category"] == []
    assert adjusted.json()["reporting_basis"] == "adjusted"
