from datetime import UTC, datetime
from uuid import uuid4

from sfi_api.models import PdfExtractionResult, PrivateObject, WorkerJob
from sfi_api.routers.privacy import _serialize_rows


def test_privacy_export_excludes_internal_storage_and_queue_fields():
    now = datetime.now(UTC)
    job = WorkerJob(
        id=uuid4(), user_id=uuid4(), task_type="pdf.extract.v1",
        payload={"object_id": "object-a"}, idempotency_key="key-a",
        request_hash="a" * 64, status="queued", attempts=0, max_attempts=5,
        available_at=now, locked_by=None, locked_until=None, lease_token=None,
        last_error_code=None, created_at=now, started_at=None, finished_at=None,
    )
    stored = PrivateObject(
        id=uuid4(), user_id=uuid4(), object_key="object-a",
        sha256="b" * 64, size_bytes=2048, content_type="application/pdf",
        created_at=now, expires_at=None, deleted_at=None,
    )

    extraction = PdfExtractionResult(
        id=uuid4(),
        job_id=job.id,
        user_id=stored.user_id,
        lease_token=uuid4(),
        private_object_id=stored.id,
        extracted_text="texto",
        char_count=5,
        page_count=1,
        content_sha256="c" * 64,
        parser_version="test",
        parser_metadata={},
        status="pending_review",
        created_at=now,
        reviewed_at=None,
    )

    exported_job = _serialize_rows([job])[0]
    exported_object = _serialize_rows([stored])[0]
    exported_extraction = _serialize_rows([extraction])[0]

    assert {"payload", "idempotency_key", "request_hash", "lease_token"}.isdisjoint(
        exported_job
    )
    assert {"object_key", "sha256"}.isdisjoint(exported_object)
    assert exported_extraction["private_object_id"] == stored.id
    assert "lease_token" not in exported_extraction
    assert "content_sha256" not in exported_extraction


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
    assert exported["schema_version"] == "1.2"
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
        "credit_card_purchase_reversals",
        "credit_card_purchase_reversal_allocations",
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
