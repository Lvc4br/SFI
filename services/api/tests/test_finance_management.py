import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(test_client):
    return test_client


def register(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "senha-forte-teste-123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_account_and_category_can_be_renamed_but_not_deleted_with_history(client):
    token = register(client, "management-finance@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta original", "account_type": "checking"},
    ).json()
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Alimentação", "category_type": "expense"},
    ).json()

    renamed_account = client.patch(
        f"/api/v1/finance/accounts/{account['id']}",
        headers=headers,
        json={"name": "Conta principal"},
    )
    assert renamed_account.status_code == 200
    assert renamed_account.json()["name"] == "Conta principal"

    renamed_category = client.patch(
        f"/api/v1/finance/categories/{category['id']}",
        headers=headers,
        json={"name": "Mercado"},
    )
    assert renamed_category.status_code == 200
    assert renamed_category.json()["name"] == "Mercado"

    transaction = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account["id"],
            "category_id": category["id"],
            "transaction_type": "expense",
            "amount": "18.50",
            "description": "Compra no mercado",
            "idempotency_key": "management-transaction-001",
        },
    )
    assert transaction.status_code == 201

    detail = client.get(
        f"/api/v1/finance/transactions/detail/{transaction.json()['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["description"] == "Compra no mercado"

    blocked_account_delete = client.delete(
        f"/api/v1/finance/accounts/{account['id']}",
        headers=headers,
    )
    blocked_category_delete = client.delete(
        f"/api/v1/finance/categories/{category['id']}",
        headers=headers,
    )
    assert blocked_account_delete.status_code == 409
    assert blocked_category_delete.status_code == 409

    account_with_balance = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Carteira com saldo", "account_type": "cash", "opening_balance": "25.00"},
    ).json()
    assert client.delete(
        f"/api/v1/finance/accounts/{account_with_balance['id']}", headers=headers
    ).status_code == 409

    unused_account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Carteira sem uso", "account_type": "cash"},
    ).json()
    unused_category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Categoria temporária", "category_type": "expense"},
    ).json()
    assert client.delete(
        f"/api/v1/finance/accounts/{unused_account['id']}", headers=headers
    ).status_code == 204
    assert client.delete(
        f"/api/v1/finance/categories/{unused_category['id']}", headers=headers
    ).status_code == 204


def test_budget_can_be_updated_and_removed_without_touching_transactions(client):
    token = register(client, "budget-management@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Transporte", "category_type": "expense"},
    ).json()
    budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category["id"],
            "period": "2026-11",
            "limit_amount": "120.00",
        },
    )
    assert budget.status_code == 201

    updated = client.patch(
        f"/api/v1/finance/budgets/{budget.json()['id']}",
        headers=headers,
        json={"limit_amount": "180.00"},
    )
    assert updated.status_code == 200
    assert updated.json()["limit_amount"] == "180.00"

    removed = client.delete(
        f"/api/v1/finance/budgets/{budget.json()['id']}",
        headers=headers,
    )
    assert removed.status_code == 204
    listing = client.get("/api/v1/finance/budgets?period=2026-11", headers=headers)
    assert listing.status_code == 200
    assert listing.json() == []
