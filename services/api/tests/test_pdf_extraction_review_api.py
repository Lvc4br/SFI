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
