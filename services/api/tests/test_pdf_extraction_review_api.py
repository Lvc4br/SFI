import uuid

from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_pdf_extraction_result_requires_authentication(test_client: TestClient) -> None:
    response = test_client.get(f"/api/v1/jobs/{uuid.uuid4()}/pdf-extraction")
    assert response.status_code == 401


def test_pdf_extraction_result_is_not_found_outside_user_scope(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "pdf-review-owner@example.com")
    job_id = uuid.uuid4()

    response = test_client.get(
        f"/api/v1/jobs/{job_id}/pdf-extraction",
        headers=headers,
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Resultado de extração não encontrado."


def test_pdf_extraction_review_rejects_invalid_decisions(test_client: TestClient) -> None:
    headers = register(test_client, "pdf-review-invalid@example.com")
    response = test_client.post(
        f"/api/v1/jobs/{uuid.uuid4()}/pdf-extraction/review",
        headers=headers,
        json={"decision": "create_transactions"},
    )
    assert response.status_code == 422

def test_pdf_candidate_preview_requires_an_accepted_user_owned_result(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "pdf-candidates-owner@example.com")
    response = test_client.get(
        f"/api/v1/jobs/{uuid.uuid4()}/pdf-extraction/candidates",
        headers=headers,
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Tarefa PDF não encontrada."


def test_pdf_candidate_import_requires_an_accepted_user_owned_result(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "pdf-candidates-import@example.com")
    response = test_client.post(
        f"/api/v1/jobs/{uuid.uuid4()}/pdf-extraction/import",
        headers=headers,
        json={
            "account_id": str(uuid.uuid4()),
            "candidate_ids": ["a" * 64],
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Tarefa PDF não encontrada."


def seed_accepted_pdf_result(
    tmp_path, user_id: str, job_id: uuid.UUID, account_id: uuid.UUID,
    account_type: str = "checking", extracted_text: str | None = None,
):
    import json
    import sqlite3
    from datetime import UTC, datetime, timedelta

    user_uuid = uuid.UUID(user_id)
    object_id = uuid.uuid4()
    result_id = uuid.uuid4()
    lease_token = uuid.uuid4()
    now = datetime.now(UTC).isoformat(sep=" ")
    expires_at = (datetime.now(UTC) + timedelta(days=30)).isoformat(sep=" ")
    content_hash = "a" * 64
    extracted_text = extracted_text or "\n".join([
        "10/12/2026 MERCADO CENTRAL - 123,45",
        "11/12/2026 SALARIO ACME + 2.000,00",
    ])

    connection = sqlite3.connect(tmp_path / "sfi-test.db")
    try:
        connection.execute(
            """
            INSERT INTO accounts (id, user_id, name, account_type, currency, opening_balance, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (account_id.hex, user_uuid.hex, "Conta Corrente", account_type, "BRL", "0.00", now),
        )
        connection.execute(
            """
            INSERT INTO worker_jobs (
                id, user_id, task_type, payload, status, attempts, max_attempts,
                available_at, locked_by, locked_until, lease_token, idempotency_key,
                request_hash, last_error_code, created_at, started_at, finished_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?, ?, NULL, ?, ?, ?)
            """,
            (
                job_id.hex,
                user_uuid.hex,
                "bank_statement.pdf.extract.v1",
                json.dumps({"private_object_id": str(object_id)}),
                "succeeded",
                1,
                5,
                now,
                "seed-pdf-job",
                content_hash,
                now,
                now,
                now,
            ),
        )
        connection.execute(
            """
            INSERT INTO private_objects (
                id, user_id, object_key, sha256, size_bytes, content_type,
                created_at, expires_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                object_id.hex,
                user_uuid.hex,
                f"users/{user_uuid.hex}/{object_id.hex}",
                content_hash,
                1024,
                "application/pdf",
                now,
                expires_at,
            ),
        )
        connection.execute(
            """
            INSERT INTO pdf_extraction_results (
                id, user_id, job_id, private_object_id, lease_token, parser_version,
                content_sha256, extracted_text, char_count, page_count, parser_metadata,
                status, created_at, reviewed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result_id.hex,
                user_uuid.hex,
                job_id.hex,
                object_id.hex,
                lease_token.hex,
                "pdf-text-v1",
                content_hash,
                extracted_text,
                len(extracted_text),
                1,
                "{}",
                "accepted",
                now,
                now,
            ),
        )
        connection.commit()
    finally:
        connection.close()
    return account_id


def test_accepted_pdf_candidates_import_incrementally_without_creating_transactions(
    test_client: TestClient,
    tmp_path,
) -> None:
    import sqlite3

    headers = register(test_client, "pdf-candidates-import-flow@example.com")
    user_id = test_client.get("/api/v1/auth/me", headers=headers).json()["id"]
    job_id = uuid.uuid4()
    account_id = seed_accepted_pdf_result(tmp_path, user_id, job_id, uuid.uuid4())
    timezone_headers = {**headers, "X-Timezone": "America/Sao_Paulo"}

    candidates_response = test_client.get(
        f"/api/v1/jobs/{job_id}/pdf-extraction/candidates",
        headers=timezone_headers,
    )
    assert candidates_response.status_code == 200
    candidates = candidates_response.json()
    assert len(candidates) == 2

    first_import = test_client.post(
        f"/api/v1/jobs/{job_id}/pdf-extraction/import",
        headers=timezone_headers,
        json={"account_id": str(account_id), "candidate_ids": [candidates[0]["candidate_id"]]},
    )
    assert first_import.status_code == 201
    assert first_import.json()["created"] == 1

    duplicate_import = test_client.post(
        f"/api/v1/jobs/{job_id}/pdf-extraction/import",
        headers=timezone_headers,
        json={"account_id": str(account_id), "candidate_ids": [candidates[0]["candidate_id"]]},
    )
    assert duplicate_import.status_code == 200
    assert duplicate_import.json()["created"] == 0
    assert duplicate_import.json()["skipped"] == 1

    second_import = test_client.post(
        f"/api/v1/jobs/{job_id}/pdf-extraction/import",
        headers=timezone_headers,
        json={"account_id": str(account_id), "candidate_ids": [candidates[1]["candidate_id"]]},
    )
    assert second_import.status_code == 201
    assert second_import.json()["created"] == 1

    connection = sqlite3.connect(tmp_path / "sfi-test.db")
    try:
        imports = connection.execute("SELECT COUNT(*) FROM bank_statement_imports").fetchone()[0]
        entries = connection.execute("SELECT COUNT(*) FROM bank_statement_entries").fetchone()[0]
        entry_statuses = connection.execute(
            "SELECT DISTINCT status FROM bank_statement_entries"
        ).fetchall()
        transactions = connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    finally:
        connection.close()

    assert imports == 1
    assert entries == 2
    assert entry_statuses == [("unmatched",)]
    assert transactions == 0

    export_response = test_client.get("/api/v1/privacy/export", headers=headers)
    assert export_response.status_code == 200
    exported = export_response.json()
    assert len(exported["bank_statement_imports"]) == 1
    assert len(exported["bank_statement_entries"]) == 2
    assert len(exported["worker_jobs"]) == 1
    assert len(exported["private_objects"]) == 1
    assert len(exported["pdf_extraction_results"]) == 1
    assert "payload" not in exported["worker_jobs"][0]
    assert "object_key" not in exported["private_objects"][0]


def test_pdf_candidate_preview_cannot_cross_user_scope(test_client: TestClient, tmp_path) -> None:
    owner_headers = register(test_client, "pdf-candidate-real-owner@example.com")
    owner_id = test_client.get("/api/v1/auth/me", headers=owner_headers).json()["id"]
    job_id = uuid.uuid4()
    seed_accepted_pdf_result(tmp_path, owner_id, job_id, uuid.uuid4())

    other_headers = register(test_client, "pdf-candidate-other-user@example.com")
    response = test_client.get(
        f"/api/v1/jobs/{job_id}/pdf-extraction/candidates",
        headers=other_headers,
    )

    assert response.status_code == 404


def test_pdf_candidate_import_cannot_cross_user_scope(test_client: TestClient, tmp_path) -> None:
    owner_headers = register(test_client, "pdf-import-real-owner@example.com")
    owner_id = test_client.get("/api/v1/auth/me", headers=owner_headers).json()["id"]
    job_id = uuid.uuid4()
    account_id = seed_accepted_pdf_result(tmp_path, owner_id, job_id, uuid.uuid4())

    other_headers = register(test_client, "pdf-import-other-user@example.com")
    response = test_client.post(
        f"/api/v1/jobs/{job_id}/pdf-extraction/import",
        headers=other_headers,
        json={"account_id": str(account_id), "candidate_ids": ["a" * 64]},
    )

    assert response.status_code == 404


def test_pdf_candidate_import_rejects_credit_card_accounts(test_client: TestClient, tmp_path) -> None:
    headers = register(test_client, "pdf-import-credit-account@example.com")
    user_id = test_client.get("/api/v1/auth/me", headers=headers).json()["id"]
    job_id = uuid.uuid4()
    account_id = seed_accepted_pdf_result(
        tmp_path, user_id, job_id, uuid.uuid4(), account_type="credit"
    )
    candidates = test_client.get(
        f"/api/v1/jobs/{job_id}/pdf-extraction/candidates",
        headers=headers,
    ).json()

    response = test_client.post(
        f"/api/v1/jobs/{job_id}/pdf-extraction/import",
        headers=headers,
        json={"account_id": str(account_id), "candidate_ids": [candidates[0]["candidate_id"]]},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Conciliação de cartões deve usar a área de faturas."


def test_pdf_candidate_import_rejects_empty_candidate_set(
    test_client: TestClient, tmp_path
) -> None:
    headers = register(test_client, "pdf-empty-candidates@example.com")
    user_id = test_client.get("/api/v1/auth/me", headers=headers).json()["id"]
    job_id = uuid.uuid4()
    account_id = seed_accepted_pdf_result(
        tmp_path,
        user_id,
        job_id,
        uuid.uuid4(),
        extracted_text="10/12/2026 LANCAMENTO SEM DIRECAO 100,00",
    )
    preview = test_client.get(
        f"/api/v1/jobs/{job_id}/pdf-extraction/candidates",
        headers=headers,
    )
    assert preview.status_code == 200
    assert preview.json() == []

    response = test_client.post(
        f"/api/v1/jobs/{job_id}/pdf-extraction/import",
        headers=headers,
        json={"account_id": str(account_id), "candidate_ids": ["a" * 64]},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Nenhum lançamento identificável foi encontrado no texto extraído."
    )
