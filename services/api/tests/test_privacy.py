def test_privacy_export_contains_user_financial_data_without_secrets(test_client):
    registered = test_client.post(
        "/api/v1/auth/register",
        json={"email": "export-owner@example.com", "password": "SenhaTeste123"},
    )
    token = registered.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    account = test_client.post(
        "/api/v1/finance/accounts",
        headers=headers,
        json={"name": "Conta de exportação", "account_type": "checking"},
    )
    category = test_client.post(
        "/api/v1/finance/categories",
        headers=headers,
        json={"name": "Salário", "category_type": "income"},
    )
    transaction = test_client.post(
        "/api/v1/finance/transactions",
        headers=headers,
        json={
            "account_id": account.json()["id"],
            "category_id": category.json()["id"],
            "transaction_type": "income",
            "amount": "3200.00",
            "description": "Pagamento",
            "idempotency_key": "privacy-export-transaction-001",
        },
    )
    assert transaction.status_code == 201

    other = test_client.post(
        "/api/v1/auth/register",
        json={"email": "export-other@example.com", "password": "SenhaTeste123"},
    )
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    other_account = test_client.post(
        "/api/v1/finance/accounts",
        headers=other_headers,
        json={"name": "Conta de outra pessoa", "account_type": "checking"},
    )
    assert other_account.status_code == 201

    response = test_client.get("/api/v1/privacy/export", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["cache-control"] == "no-store"
    exported = response.json()
    assert exported["schema_version"] == "1.1"
    assert exported["user"]["email"] == "export-owner@example.com"
    assert exported["user"]["updated_at"] is not None
    assert "token_version" not in exported["user"]
    assert "password_hash" not in exported["user"]
    assert len(exported["accounts"]) == 1
    assert exported["accounts"][0]["name"] == "Conta de exportação"
    assert len(exported["categories"]) == 1
    assert len(exported["transactions"]) == 1
    assert exported["transactions"][0]["id"] == transaction.json()["id"]
    assert exported["transactions"][0]["amount"] == "3200.00"
    assert "idempotency_key" not in exported["transactions"][0]
    assert exported["pdf_extraction_results"] == []
    assert "refresh_tokens" not in exported
    assert all(
        item["name"] != "Conta de outra pessoa" for item in exported["accounts"]
    )

    expected_collections = {
        "credit_cards",
        "credit_card_invoices",
        "credit_card_purchases",
        "credit_card_installments",
        "credit_card_invoice_payments",
        "debts",
        "debt_payments",
        "savings_goals",
        "goal_contributions",
        "patrimony_items",
        "investment_positions",
        "investment_events",
        "investment_valuations",
        "investment_instrument_mappings",
        "investment_quote_observations",
        "catalog_products",
        "catalog_product_variants",
        "catalog_price_observations",
        "pantry_products",
        "pantry_lots",
        "pantry_operations",
        "pantry_movements",
        "pantry_notification_preferences",
        "shopping_lists",
        "shopping_list_items",
        "fiscal_documents",
        "fiscal_document_items",
        "fiscal_return_reviews",
        "bank_statement_imports",
        "bank_statement_entries",
        "worker_jobs",
        "private_objects",
    }
    assert expected_collections <= exported.keys()
    assert "password_reset_tokens" not in exported
    assert "rate_limit_buckets" not in exported
