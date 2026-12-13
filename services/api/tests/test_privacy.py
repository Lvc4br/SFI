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
    exported = response.json()
    assert exported["schema_version"] == "1.0"
    assert exported["user"]["email"] == "export-owner@example.com"
    assert "password_hash" not in exported["user"]
    assert len(exported["accounts"]) == 1
    assert exported["accounts"][0]["name"] == "Conta de exportação"
    assert len(exported["categories"]) == 1
    assert len(exported["transactions"]) == 1
    assert exported["transactions"][0]["id"] == transaction.json()["id"]
    assert exported["transactions"][0]["amount"] == "3200.00"
    assert "idempotency_key" not in exported["transactions"][0]
    assert exported["bank_statement_imports"] == []
    assert exported["bank_statement_entries"] == []
    assert exported["worker_jobs"] == []
    assert exported["private_objects"] == []
    assert exported["pdf_extraction_results"] == []
    assert "refresh_tokens" not in exported
    assert all(
        item["name"] != "Conta de outra pessoa" for item in exported["accounts"]
    )


def test_privacy_export_redacts_internal_worker_and_storage_fields():
    import uuid
    from datetime import UTC, datetime

    from sfi_api.models.private_object import PrivateObject
    from sfi_api.models.worker_job import WorkerJob
    from sfi_api.routers.privacy import _serialize_rows

    user_id = uuid.uuid4()
    job = WorkerJob(
        user_id=user_id,
        task_type="bank_statement.pdf.extract.v1",
        payload={"private_object_id": str(uuid.uuid4())},
        idempotency_key="private-idempotency-key",
        request_hash="a" * 64,
        locked_by="worker-internal-01",
        locked_until=datetime.now(UTC),
        lease_token=uuid.uuid4(),
    )
    private_object = PrivateObject(
        user_id=user_id,
        object_key=f"users/{user_id.hex}/{uuid.uuid4().hex}",
        sha256="b" * 64,
        size_bytes=1024,
        content_type="application/pdf",
    )

    exported_job = _serialize_rows([job])[0]
    exported_object = _serialize_rows([private_object])[0]

    assert "payload" not in exported_job
    assert "idempotency_key" not in exported_job
    assert "lease_token" not in exported_job
    assert "locked_by" not in exported_job
    assert "locked_until" not in exported_job
    assert "object_key" not in exported_object
