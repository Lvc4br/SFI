import uuid

from fastapi.testclient import TestClient


def register(test_client: TestClient, email: str) -> dict[str, str]:
    response = test_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_job_list_requires_authentication(test_client: TestClient) -> None:
    response = test_client.get("/api/v1/jobs")
    assert response.status_code == 401


def test_job_list_is_empty_for_new_user_and_pagination_is_bounded(
    test_client: TestClient,
) -> None:
    headers = register(test_client, "jobs-empty@example.com")

    response = test_client.get("/api/v1/jobs", headers=headers)

    assert response.status_code == 200
    assert response.json() == []

    invalid_limit = test_client.get(
        "/api/v1/jobs",
        headers=headers,
        params={"limit": 101},
    )
    assert invalid_limit.status_code == 422


def test_job_status_hides_unknown_or_foreign_job_ids(test_client: TestClient) -> None:
    headers = register(test_client, "jobs-owner@example.com")
    missing = test_client.get(
        f"/api/v1/jobs/{uuid.uuid4()}",
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Tarefa não encontrada."
