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
