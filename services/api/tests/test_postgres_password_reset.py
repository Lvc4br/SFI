from urllib.parse import parse_qs, urlsplit

from sfi_api.config import Settings


def test_postgres_password_recovery_works_with_tenant_rls(
    postgres_test_runner, monkeypatch
):
    settings = Settings(
        smtp_host="smtp.example.com",
        smtp_username="sfi",
        smtp_password="test-smtp-password",
        smtp_from_email="no-reply@sfi.example.com",
        frontend_base_url="https://sfi.example.com",
    )
    monkeypatch.setattr("sfi_api.routers.auth.get_settings", lambda: settings)
    sent = {}

    async def capture_email(email, reset_url):
        sent["email"] = email
        sent["url"] = reset_url

    monkeypatch.setattr("sfi_api.routers.auth.send_password_reset_email", capture_email)

    async def scenario(client, session_factory):
        registered = await client.post(
            "/api/v1/auth/register",
            json={"email": "pg-password-reset@example.com", "password": "Original123"},
        )
        assert registered.status_code == 201

        requested = await client.post(
            "/api/v1/auth/password/forgot",
            json={"email": "pg-password-reset@example.com"},
        )
        assert requested.status_code == 202
        assert sent["email"] == "pg-password-reset@example.com"
        reset_token = parse_qs(urlsplit(sent["url"]).query)["token"][0]

        reset = await client.post(
            "/api/v1/auth/password/reset",
            json={"token": reset_token, "new_password": "NovaSenha456"},
        )
        assert reset.status_code == 200

        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "pg-password-reset@example.com", "password": "NovaSenha456"},
        )
        assert login.status_code == 200

    postgres_test_runner(scenario)
