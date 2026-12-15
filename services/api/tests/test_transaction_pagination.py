import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(test_client):
    return test_client


def register(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_transaction_page_filters_search_and_reports_total(client):
    headers = {"Authorization": f"Bearer {register(client, 'transaction-page@example.com')}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    ).json()
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Mercado", "category_type": "expense"},
    ).json()
    for index, description in enumerate(
        ["Compra arroz", "Compra feijão", "Pagamento aluguel"], start=1
    ):
        response = client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account["id"],
                "category_id": category["id"] if index < 3 else None,
                "transaction_type": "expense",
                "amount": f"{index * 10}.00",
                "description": description,
                "idempotency_key": f"transaction-page-key-{index:04d}",
            },
        )
        assert response.status_code == 201

    first_page = client.get(
        "/api/v1/finance/transactions/page?search=Compra&limit=1&offset=0",
        headers=headers,
    )
    assert first_page.status_code == 200
    assert first_page.json()["total"] == 2
    assert len(first_page.json()["items"]) == 1
    assert first_page.json()["limit"] == 1
    assert first_page.json()["offset"] == 0

    second_page = client.get(
        "/api/v1/finance/transactions/page?search=Compra&limit=1&offset=1",
        headers=headers,
    )
    assert second_page.status_code == 200
    assert second_page.json()["total"] == 2
    assert len(second_page.json()["items"]) == 1
    assert second_page.json()["items"][0]["id"] != first_page.json()["items"][0]["id"]

    category_page = client.get(
        f"/api/v1/finance/transactions/page?category_id={category['id']}&limit=10",
        headers=headers,
    )
    assert category_page.status_code == 200
    assert category_page.json()["total"] == 2


def test_budget_spending_excludes_reversed_expenses(client):
    headers = {"Authorization": f"Bearer {register(client, 'budget-reversal@example.com')}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    ).json()
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Restaurante", "category_type": "expense"},
    ).json()
    budget = client.post(
        "/api/v1/finance/budgets",
        headers=headers,
        json={
            "category_id": category["id"],
            "period": "2026-11",
            "limit_amount": "200.00",
        },
    )
    assert budget.status_code == 201
    expense = client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account["id"],
            "category_id": category["id"],
            "transaction_type": "expense",
            "amount": "45.00",
            "description": "Jantar",
            "occurred_at": "2026-11-12T12:00:00+00:00",
            "idempotency_key": "budget-reversal-expense-001",
        },
    )
    assert expense.status_code == 201
    reversed_expense = client.post(
        f"/api/v1/finance/transactions/{expense.json()['id']}/reverse",
        headers=headers,
        params={"idempotency_key": "budget-reversal-reverse-001"},
    )
    assert reversed_expense.status_code == 201

    budgets = client.get("/api/v1/finance/budgets?period=2026-11", headers=headers)
    assert budgets.status_code == 200
    assert budgets.json()[0]["spent_amount"] == "0.00"
    assert budgets.json()[0]["remaining_amount"] == "200.00"


def test_transaction_page_uses_stable_id_tiebreaker_across_pages(client):
    headers = {"Authorization": f"Bearer {register(client, 'transaction-stable-order@example.com')}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta", "account_type": "checking"},
    ).json()
    occurred_at = "2026-12-01T12:00:00+00:00"
    created_ids = []
    for index in range(3):
        response = client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account["id"],
                "transaction_type": "expense",
                "amount": "1.00",
                "description": f"Desempate {index}",
                "occurred_at": occurred_at,
                "idempotency_key": f"stable-order-transaction-{index:04d}",
            },
        )
        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    first = client.get(
        "/api/v1/finance/transactions/page?limit=2&offset=0", headers=headers
    )
    second = client.get(
        "/api/v1/finance/transactions/page?limit=2&offset=2", headers=headers
    )
    assert first.status_code == second.status_code == 200
    returned_ids = [item["id"] for item in first.json()["items"] + second.json()["items"]]
    assert returned_ids == sorted(created_ids, reverse=True)
    assert len(set(returned_ids)) == 3
