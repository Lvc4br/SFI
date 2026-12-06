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


def test_shopping_list_completion_creates_financial_expense(client):
    token = register(client, "shopping-owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta principal", "account_type": "checking"},
    )
    category = client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Mercado", "category_type": "expense"},
    )
    shopping_list = client.post(
        "/api/v1/planning/shopping-lists",
        headers=headers,
        json={"name": "Compras da semana"},
    )
    assert shopping_list.status_code == 201
    list_id = shopping_list.json()["id"]

    item = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=headers,
        json={
            "name": "Arroz",
            "quantity": "2",
            "estimated_unit_price": "5.50",
            "category_id": category.json()["id"],
        },
    )
    assert item.status_code == 201
    item_id = item.json()["id"]

    updated = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item_id}",
        headers=headers,
        json={"quantity": "3", "estimated_unit_price": "5.00"},
    )
    assert updated.status_code == 200
    assert updated.json()["quantity"] == "3.000"

    completed = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item_id}/complete",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "actual_total": "14.90",
            "occurred_at": "2026-11-28T12:00:00+00:00",
            "idempotency_key": "shopping-item-expense-001",
        },
    )
    assert completed.status_code == 200
    assert completed.json()["is_completed"] is True
    assert completed.json()["actual_total"] == "14.90"
    assert completed.json()["expense_transaction_id"]

    listed = client.get(f"/api/v1/planning/shopping-lists/{list_id}", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["estimated_total"] == "15.00"
    assert listed.json()["actual_total"] == "14.90"
    assert listed.json()["completed_items"] == 1

    transactions = client.get("/api/v1/finance/transactions", headers=headers)
    generated = [
        row for row in transactions.json()
        if row["id"] == completed.json()["expense_transaction_id"]
    ]
    assert len(generated) == 1
    assert generated[0]["transaction_type"] == "expense"
    assert generated[0]["amount"] == "14.90"
    assert generated[0]["category_id"] == category.json()["id"]

    retry = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item_id}/complete",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "actual_total": "14.90",
            "idempotency_key": "shopping-item-expense-001",
        },
    )
    assert retry.status_code == 200
    assert (
        retry.json()["expense_transaction_id"]
        == completed.json()["expense_transaction_id"]
    )

    repeated = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item_id}/complete",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "actual_total": "14.90",
            "idempotency_key": "shopping-item-expense-002",
        },
    )
    assert repeated.status_code == 409

    deleted = client.delete(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=headers,
    )
    assert deleted.status_code == 409


def test_shopping_lists_are_private_and_validate_categories(client):
    owner = {"Authorization": f"Bearer {register(client, 'shopping-private@example.com')}"}
    other = {"Authorization": f"Bearer {register(client, 'shopping-other@example.com')}"}
    shopping_list = client.post(
        "/api/v1/planning/shopping-lists",
        headers=owner,
        json={"name": "Lista privada"},
    )
    list_id = shopping_list.json()["id"]

    hidden = client.get(f"/api/v1/planning/shopping-lists/{list_id}", headers=other)
    assert hidden.status_code == 404

    foreign_category = client.post(
        "/api/v1/finance/categories",
        headers=other,
        json={"name": "Mercado", "category_type": "expense"},
    )
    invalid_item = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=owner,
        json={"name": "Item", "category_id": foreign_category.json()["id"]},
    )
    assert invalid_item.status_code == 422

    item = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=owner,
        json={"name": "Item removível", "quantity": "1"},
    )
    assert item.status_code == 201
    removed = client.delete(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item.json()['id']}",
        headers=owner,
    )
    assert removed.status_code == 204

    deleted_list = client.delete(f"/api/v1/planning/shopping-lists/{list_id}", headers=owner)
    assert deleted_list.status_code == 204


def test_shopping_item_cannot_be_read_or_changed_by_another_user(client):
    owner = {"Authorization": f"Bearer {register(client, 'shopping-item-owner@example.com')}"}
    other = {"Authorization": f"Bearer {register(client, 'shopping-item-other@example.com')}"}
    account = client.post(
        "/api/v1/finance/accounts",
        headers=owner,
        json={"name": "Conta", "account_type": "checking"},
    )
    shopping_list = client.post(
        "/api/v1/planning/shopping-lists",
        headers=owner,
        json={"name": "Privada"},
    )
    list_id = shopping_list.json()["id"]
    item = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=owner,
        json={"name": "Item protegido"},
    )
    item_id = item.json()["id"]

    foreign_update = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item_id}",
        headers=other,
        json={"name": "Alteração indevida"},
    )
    foreign_delete = client.delete(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item_id}",
        headers=other,
    )
    foreign_complete = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item_id}/complete",
        headers=other,
        json={
            "account_id": account.json()["id"],
            "actual_total": "10.00",
            "idempotency_key": "foreign-shopping-key-001",
        },
    )
    assert foreign_update.status_code == 404
    assert foreign_delete.status_code == 404
    assert foreign_complete.status_code == 404

    still_owned = client.get(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=owner,
    )
    assert still_owned.status_code == 200
    assert still_owned.json()["items"][0]["name"] == "Item protegido"
    assert still_owned.json()["items"][0]["is_completed"] is False



def test_shopping_items_link_only_to_owned_catalog_variants(client):
    owner = {
        "Authorization": f"Bearer {register(client, 'shopping-catalog-owner@example.com')}"
    }
    other = {
        "Authorization": f"Bearer {register(client, 'shopping-catalog-other@example.com')}"
    }
    shopping_list = client.post(
        "/api/v1/planning/shopping-lists",
        headers=owner,
        json={"name": "Lista ligada ao catálogo"},
    )
    assert shopping_list.status_code == 201
    list_id = shopping_list.json()["id"]

    owner_product = client.post(
        "/api/v1/catalog/products",
        headers=owner,
        json={"name": "Arroz"},
    )
    assert owner_product.status_code == 201
    owner_variant = client.post(
        f"/api/v1/catalog/products/{owner_product.json()['id']}/variants",
        headers=owner,
        json={
            "variant_name": "Pacote 5 kg",
            "package_quantity": "5",
            "package_unit": "kg",
        },
    )
    assert owner_variant.status_code == 201

    other_product = client.post(
        "/api/v1/catalog/products",
        headers=other,
        json={"name": "Produto privado"},
    )
    assert other_product.status_code == 201
    other_variant = client.post(
        f"/api/v1/catalog/products/{other_product.json()['id']}/variants",
        headers=other,
        json={
            "variant_name": "Unidade",
            "package_quantity": "1",
            "package_unit": "un",
        },
    )
    assert other_variant.status_code == 201

    item = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=owner,
        json={
            "name": "Arroz",
            "quantity": "2",
            "estimated_unit_price": "12.50",
            "catalog_product_id": owner_product.json()["id"],
            "catalog_variant_id": owner_variant.json()["id"],
        },
    )
    assert item.status_code == 201
    assert item.json()["catalog_product_id"] == owner_product.json()["id"]
    assert item.json()["catalog_variant_id"] == owner_variant.json()["id"]

    partial_mapping = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=owner,
        json={
            "name": "Mapeamento incompleto",
            "catalog_product_id": owner_product.json()["id"],
        },
    )
    assert partial_mapping.status_code == 422

    foreign_mapping = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=owner,
        json={
            "name": "Produto externo",
            "catalog_product_id": other_product.json()["id"],
            "catalog_variant_id": other_variant.json()["id"],
        },
    )
    assert foreign_mapping.status_code == 422

    mismatched_update = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item.json()['id']}",
        headers=owner,
        json={
            "catalog_product_id": owner_product.json()["id"],
            "catalog_variant_id": other_variant.json()["id"],
        },
    )
    assert mismatched_update.status_code == 422

    listed = client.get(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=owner,
    )
    assert listed.status_code == 200
    assert listed.json()["items"][0]["catalog_variant_id"] == owner_variant.json()["id"]

    cleared = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item.json()['id']}",
        headers=owner,
        json={"catalog_product_id": None, "catalog_variant_id": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["catalog_product_id"] is None
    assert cleared.json()["catalog_variant_id"] is None



def test_shopping_budget_and_item_target_prices_are_calculated(client):
    headers = {
        "Authorization": f"Bearer {register(client, 'shopping-budget@example.com')}"
    }
    shopping_list = client.post(
        "/api/v1/planning/shopping-lists",
        headers=headers,
        json={"name": "Compras com orçamento", "budget_limit": "100.00"},
    )
    assert shopping_list.status_code == 201
    list_id = shopping_list.json()["id"]
    assert shopping_list.json()["budget_limit"] == "100.00"
    assert shopping_list.json()["budget_remaining"] == "100.00"
    assert shopping_list.json()["is_over_budget"] is False

    item = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items",
        headers=headers,
        json={
            "name": "Café",
            "quantity": "3",
            "estimated_unit_price": "12.50",
            "target_unit_price": "10.00",
        },
    )
    assert item.status_code == 201
    assert item.json()["target_unit_price"] == "10.00"

    listed = client.get(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=headers,
    )
    assert listed.status_code == 200
    assert listed.json()["estimated_total"] == "37.50"
    assert listed.json()["projected_total"] == "37.50"
    assert listed.json()["budget_remaining"] == "62.50"
    assert listed.json()["is_over_budget"] is False

    updated_budget = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=headers,
        json={"budget_limit": "30.00"},
    )
    assert updated_budget.status_code == 200
    assert updated_budget.json()["budget_remaining"] == "-7.50"
    assert updated_budget.json()["is_over_budget"] is True

    updated_target = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item.json()['id']}",
        headers=headers,
        json={"target_unit_price": "11.00"},
    )
    assert updated_target.status_code == 200
    assert updated_target.json()["target_unit_price"] == "11.00"

    account = client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta orçamento", "account_type": "checking"},
    )
    assert account.status_code == 201
    completed = client.post(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item.json()['id']}/complete",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "actual_total": "20.00",
            "idempotency_key": "shopping-budget-complete-001",
        },
    )
    assert completed.status_code == 200
    after_completion = client.get(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=headers,
    )
    assert after_completion.status_code == 200
    assert after_completion.json()["projected_total"] == "20.00"
    assert after_completion.json()["budget_remaining"] == "10.00"
    assert after_completion.json()["is_over_budget"] is False

    invalid_budget = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=headers,
        json={"budget_limit": "-1.00"},
    )
    assert invalid_budget.status_code == 422

    invalid_target = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}/items/{item.json()['id']}",
        headers=headers,
        json={"target_unit_price": "-1.00"},
    )
    assert invalid_target.status_code == 422

    cleared = client.patch(
        f"/api/v1/planning/shopping-lists/{list_id}",
        headers=headers,
        json={"budget_limit": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["budget_limit"] is None
    assert cleared.json()["budget_remaining"] is None
    assert cleared.json()["is_over_budget"] is False
