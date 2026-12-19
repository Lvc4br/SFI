from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest

from sfi_api.config import Settings


@pytest.fixture


def client(test_client):
    return test_client


def test_register_login_and_authenticated_profile(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "  Luca@Example.com ", "password": "SenhaForte123"},
    )
    assert registered.status_code == 201
    body = registered.json()
    assert body["user"]["email"] == "luca@example.com"
    assert body["token_type"] == "bearer"
    assert body["refresh_token"]
    assert "password_hash" not in body["user"]

    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": "LUCA@example.com", "password": "SenhaForte123"},
    )
    assert logged_in.status_code == 200
    token = logged_in.json()["access_token"]
    assert logged_in.json()["refresh_token"]

    profile = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["email"] == "luca@example.com"


@pytest.mark.parametrize("password", ["12345678", "x" * 128])


def test_registration_accepts_password_length_boundaries(client, password):
    email = f"boundary-{len(password)}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200


def test_duplicate_email_is_rejected(client):
    payload = {"email": "luca@example.com", "password": "SenhaForte123"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    duplicate = client.post(
        "/api/v1/auth/register",
        json={"email": "LUCA@example.com", "password": "OutraForte456"},
    )
    assert duplicate.status_code == 409


def test_invalid_credentials_and_protected_route(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": "SenhaErrada"},
    )
    assert response.status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_registration_requires_password_between_8_and_128_characters(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "new@example.com", "password": "short"},
    )
    assert response.status_code == 422


def test_login_rejects_passwords_outside_8_to_128_characters(client):
    too_short = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": "short"},
    )
    too_long = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": "x" * 129},
    )
    assert too_short.status_code == 422
    assert too_long.status_code == 422


def test_registration_rejects_password_longer_than_128_characters(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "long@example.com", "password": "x" * 129},
    )
    assert response.status_code == 422


def test_logout_revokes_only_the_current_access_token(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "logout@example.com", "password": "SenhaForte123"},
    )
    assert registered.status_code == 201
    original_token = registered.json()["access_token"]
    original_headers = {"Authorization": f"Bearer {original_token}"}

    assert client.get("/api/v1/auth/me", headers=original_headers).status_code == 200

    logged_out = client.post("/api/v1/auth/logout", headers=original_headers)
    assert logged_out.status_code == 204
    assert client.get("/api/v1/auth/me", headers=original_headers).status_code == 401

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "logout@example.com", "password": "SenhaForte123"},
    )
    assert new_login.status_code == 200
    new_headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 200


def test_refresh_token_rotates_and_reuse_revokes_family(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "refresh@example.com", "password": "SenhaForte123"},
    )
    assert registered.status_code == 201
    original = registered.json()["refresh_token"]

    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": original})
    assert rotated.status_code == 200
    replacement = rotated.json()["refresh_token"]
    assert replacement != original
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {rotated.json()['access_token']}"},
    ).status_code == 200

    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": original})
    assert reused.status_code == 401
    family_revoked = client.post("/api/v1/auth/refresh", json={"refresh_token": replacement})
    assert family_revoked.status_code == 401


def test_unknown_refresh_token_is_rejected(client):
    response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "x" * 64},
    )
    assert response.status_code == 401


def test_logout_revokes_refresh_token_family(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "logout-refresh@example.com", "password": "SenhaForte123"},
    )
    assert registered.status_code == 201
    body = registered.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}

    logged_out = client.post(
        "/api/v1/auth/logout",
        headers=headers,
        json={"refresh_token": body["refresh_token"]},
    )
    assert logged_out.status_code == 204

    refresh_attempt = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": body["refresh_token"]},
    )
    assert refresh_attempt.status_code == 401


def test_logout_does_not_revoke_another_users_refresh_family(client):
    first = client.post(
        "/api/v1/auth/register",
        json={"email": "logout-owner@example.com", "password": "SenhaForte123"},
    ).json()
    second = client.post(
        "/api/v1/auth/register",
        json={"email": "logout-other@example.com", "password": "SenhaForte123"},
    ).json()

    response = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {first['access_token']}"},
        json={"refresh_token": second["refresh_token"]},
    )
    assert response.status_code == 204

    second_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second["refresh_token"]},
    )
    assert second_refresh.status_code == 200


def test_change_password_invalidates_all_access_and_refresh_tokens(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "change-password@example.com", "password": "Original123"},
    ).json()
    second_session = client.post(
        "/api/v1/auth/login",
        json={"email": "change-password@example.com", "password": "Original123"},
    ).json()

    changed = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {registered['access_token']}"},
        json={
            "current_password": "Original123",
            "new_password": "NovaForte456",
        },
    )
    assert changed.status_code == 204

    for token in (registered["access_token"], second_session["access_token"]):
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        ).status_code == 401

    for token in (registered["refresh_token"], second_session["refresh_token"]):
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": token}).status_code == 401

    assert client.post(
        "/api/v1/auth/login",
        json={"email": "change-password@example.com", "password": "Original123"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "change-password@example.com", "password": "NovaForte456"},
    ).status_code == 200


def test_change_password_rejects_wrong_current_password(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "wrong-current@example.com", "password": "Original123"},
    ).json()
    response = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {registered['access_token']}"},
        json={
            "current_password": "SenhaErrada",
            "new_password": "NovaForte456",
        },
    )
    assert response.status_code == 401


def test_logout_all_revokes_every_session_for_the_user(client):
    first = client.post(
        "/api/v1/auth/register",
        json={"email": "logout-all@example.com", "password": "Original123"},
    ).json()
    second = client.post(
        "/api/v1/auth/login",
        json={"email": "logout-all@example.com", "password": "Original123"},
    ).json()

    response = client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {first['access_token']}"},
    )
    assert response.status_code == 204

    for token in (first["access_token"], second["access_token"]):
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        ).status_code == 401

    for token in (first["refresh_token"], second["refresh_token"]):
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": token}).status_code == 401

    assert client.post(
        "/api/v1/auth/login",
        json={"email": "logout-all@example.com", "password": "Original123"},
    ).status_code == 200


def test_password_recovery_is_generic_one_time_and_revokes_sessions(client, monkeypatch):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "password-reset@example.com", "password": "Original123"},
    ).json()

    settings = Settings(
        smtp_host="smtp.example.com",
        smtp_username="sfi",
        smtp_password="test-smtp-password",
        smtp_from_email="no-reply@sfi.example.com",
        frontend_base_url="http://localhost:5173",
    )
    monkeypatch.setattr("sfi_api.routers.auth.get_settings", lambda: settings)
    sent = {}

    async def capture_email(email, reset_url):
        sent["email"] = email
        sent["url"] = reset_url

    monkeypatch.setattr("sfi_api.routers.auth.send_password_reset_email", capture_email)

    existing = client.post(
        "/api/v1/auth/password/forgot",
        json={"email": "PASSWORD-RESET@example.com"},
    )
    missing = client.post(
        "/api/v1/auth/password/forgot",
        json={"email": "unknown-reset@example.com"},
    )
    assert existing.status_code == 202
    assert missing.status_code == 202
    assert existing.json() == missing.json()
    assert sent["email"] == "password-reset@example.com"

    reset_token = parse_qs(urlsplit(sent["url"]).query)["token"][0]
    reset = client.post(
        "/api/v1/auth/password/reset",
        json={"token": reset_token, "new_password": "NovaSenha456"},
    )
    assert reset.status_code == 200

    assert client.post(
        "/api/v1/auth/password/reset",
        json={"token": reset_token, "new_password": "OutraSenha789"},
    ).status_code == 400
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {registered['access_token']}"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": registered["refresh_token"]},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "password-reset@example.com", "password": "Original123"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "password-reset@example.com", "password": "NovaSenha456"},
    ).status_code == 200


def test_password_reset_rejects_unknown_token(client):
    response = client.post(
        "/api/v1/auth/password/reset",
        json={"token": "x" * 64, "new_password": "NovaSenha456"},
    )
    assert response.status_code == 400


def test_login_rate_limit_blocks_repeated_attempts(client):
    payload = {
        "email": "rate-limit-login@example.com",
        "password": "SenhaIncorreta123",
    }
    for _ in range(10):
        response = client.post("/api/v1/auth/login", json=payload)
        assert response.status_code == 401

    blocked = client.post("/api/v1/auth/login", json=payload)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    assert payload["email"] not in blocked.text
    assert "key_hash" not in blocked.text
    assert "identifier" not in blocked.text


def test_password_recovery_rate_limit_is_generic_and_bounded(client):
    payload = {"email": "rate-limit-recovery@example.com"}
    for _ in range(3):
        response = client.post("/api/v1/auth/password/forgot", json=payload)
        assert response.status_code == 202
        assert response.json()["message"] == (
            "Se o e-mail estiver cadastrado, enviaremos instruções para redefinir a senha."
        )

    blocked = client.post("/api/v1/auth/password/forgot", json=payload)
    assert blocked.status_code == 429


def test_change_password_rate_limit_blocks_repeated_password_guesses(client):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": "rate-limit-change@example.com", "password": "SenhaAtual123"},
    )
    assert registered.status_code == 201
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    payload = {
        "current_password": "SenhaErrada123",
        "new_password": "NovaSenha456",
    }

    for _ in range(5):
        response = client.post(
            "/api/v1/auth/change-password",
            headers=headers,
            json=payload,
        )
        assert response.status_code == 401

    blocked = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json=payload,
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_browser_session_uses_http_only_cookies_and_csrf(client):
    csrf = client.get("/api/v1/auth/session/csrf")
    assert csrf.status_code == 200
    token = csrf.json()["csrf_token"]
    csrf_cookie = csrf.cookies.get("sfi_csrf")
    assert csrf_cookie == token
    assert "httponly" not in csrf.headers.get("set-cookie", "").lower()

    headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": token}
    login = client.post(
        "/api/v1/auth/session/register",
        headers=headers,
        json={"email": "browser-session@example.com", "password": "SenhaForte123"},
    )
    assert login.status_code == 201
    assert "access_token" not in login.json()
    assert "refresh_token" not in login.json()

    cookies = login.headers.get_list("set-cookie")
    access_cookie = next(value for value in cookies if value.startswith("sfi_access="))
    refresh_cookie = next(value for value in cookies if value.startswith("sfi_refresh="))
    assert "httponly" in access_cookie.lower()
    assert "httponly" in refresh_cookie.lower()
    assert "path=/api/v1" in access_cookie.lower()
    assert "path=/api/v1/auth/session" in refresh_cookie.lower()

    profile = client.get("/api/v1/auth/me")
    assert profile.status_code == 200
    assert profile.json()["email"] == "browser-session@example.com"


def test_browser_session_rejects_missing_csrf_and_untrusted_origin(client):
    csrf = client.get("/api/v1/auth/session/csrf")
    token = csrf.json()["csrf_token"]
    missing_header = client.post(
        "/api/v1/auth/session/register",
        headers={"Origin": "http://localhost:5173"},
        json={"email": "csrf-missing@example.com", "password": "SenhaForte123"},
    )
    assert missing_header.status_code == 403

    wrong_origin = client.post(
        "/api/v1/auth/session/register",
        headers={"Origin": "https://attacker.example", "X-CSRF-Token": token},
        json={"email": "csrf-origin@example.com", "password": "SenhaForte123"},
    )
    assert wrong_origin.status_code == 403


def test_browser_session_refresh_rotates_cookie_and_logout_clears_it(client):
    csrf = client.get("/api/v1/auth/session/csrf").json()["csrf_token"]
    headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": csrf}
    registered = client.post(
        "/api/v1/auth/session/register",
        headers=headers,
        json={"email": "browser-refresh@example.com", "password": "SenhaForte123"},
    )
    assert registered.status_code == 201
    old_refresh = client.cookies.get("sfi_refresh")

    rotated = client.post("/api/v1/auth/session/refresh", headers=headers)
    assert rotated.status_code == 200
    assert client.cookies.get("sfi_refresh") != old_refresh
    assert client.cookies.get("sfi_csrf") == csrf

    logged_out = client.post("/api/v1/auth/session/logout", headers=headers)
    assert logged_out.status_code == 204
    assert client.post("/api/v1/auth/session/refresh", headers=headers).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_browser_csrf_bootstrap_keeps_existing_token_stable(client):
    first = client.get("/api/v1/auth/session/csrf")
    token = first.json()["csrf_token"]
    second = client.get("/api/v1/auth/session/csrf")
    assert second.json()["csrf_token"] == token
    assert second.cookies.get("sfi_csrf") == token

def test_browser_session_change_password_clears_auth_cookies_and_allows_relogin(client):
    csrf = client.get("/api/v1/auth/session/csrf").json()["csrf_token"]
    headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": csrf}
    registered = client.post(
        "/api/v1/auth/session/register",
        headers=headers,
        json={"email": "browser-password-change@example.com", "password": "Original123"},
    )
    assert registered.status_code == 201
    old_access = client.cookies.get("sfi_access")

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "Original123", "new_password": "NovaForte456"},
    )
    assert changed.status_code == 204
    assert client.cookies.get("sfi_access") is None
    assert client.cookies.get("sfi_refresh") is None
    assert client.cookies.get("sfi_csrf") == csrf
    assert client.get("/api/v1/auth/me").status_code == 401

    old_access_profile = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {old_access}"},
    )
    assert old_access_profile.status_code == 401

    old_password = client.post(
        "/api/v1/auth/session/login",
        headers=headers,
        json={"email": "browser-password-change@example.com", "password": "Original123"},
    )
    assert old_password.status_code == 401
    new_password = client.post(
        "/api/v1/auth/session/login",
        headers=headers,
        json={"email": "browser-password-change@example.com", "password": "NovaForte456"},
    )
    assert new_password.status_code == 200
    assert client.cookies.get("sfi_access")
    assert client.cookies.get("sfi_refresh")


def test_browser_session_logout_all_revokes_all_sessions_and_clears_cookies(client):
    csrf = client.get("/api/v1/auth/session/csrf").json()["csrf_token"]
    headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": csrf}
    registered = client.post(
        "/api/v1/auth/session/register",
        headers=headers,
        json={"email": "browser-logout-all@example.com", "password": "Original123"},
    )
    assert registered.status_code == 201
    second_session = client.post(
        "/api/v1/auth/login",
        json={"email": "browser-logout-all@example.com", "password": "Original123"},
    )
    assert second_session.status_code == 200

    logged_out = client.post("/api/v1/auth/logout-all", headers=headers)
    assert logged_out.status_code == 204
    assert client.cookies.get("sfi_access") is None
    assert client.cookies.get("sfi_refresh") is None
    assert client.cookies.get("sfi_csrf") == csrf
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {second_session.json()['access_token']}"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_session.json()["refresh_token"]},
    ).status_code == 401




def test_registration_rate_limit_blocks_repeated_attempts(client):
    payload = {
        "email": "rate-limit-register@example.com",
        "password": "SenhaForte123",
    }
    for attempt in range(5):
        response = client.post("/api/v1/auth/register", json=payload)
        assert response.status_code == (201 if attempt == 0 else 409)

    blocked = client.post("/api/v1/auth/register", json=payload)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_refresh_rate_limit_blocks_repeated_invalid_tokens(client, monkeypatch):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 15, 12, 0, 0, tzinfo=tz or UTC)

    # The rate limiter uses fixed 60-second windows. Keep this test independent
    # of wall-clock minute boundaries while exercising the actual threshold.
    monkeypatch.setattr("sfi_api.rate_limit.datetime", FrozenDateTime)

    payload = {"refresh_token": "invalid-refresh-token-" + "x" * 48}
    for _ in range(30):
        response = client.post("/api/v1/auth/refresh", json=payload)
        assert response.status_code == 401

    blocked = client.post("/api/v1/auth/refresh", json=payload)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_password_reset_rate_limit_blocks_repeated_invalid_tokens(client):
    payload = {
        "token": "invalid-reset-token-" + "x" * 48,
        "new_password": "NovaSenha456",
    }
    for _ in range(10):
        response = client.post("/api/v1/auth/password/reset", json=payload)
        assert response.status_code == 400

    blocked = client.post("/api/v1/auth/password/reset", json=payload)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0



def test_login_ip_rate_limit_aggregates_distinct_emails(client):
    for index in range(30):
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": f"ip-limit-{index}@example.com",
                "password": "SenhaIncorreta123",
            },
        )
        assert response.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "ip-limit-final@example.com", "password": "SenhaIncorreta123"},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_password_forgot_ip_rate_limit_aggregates_distinct_emails(client):
    for index in range(10):
        response = client.post(
            "/api/v1/auth/password/forgot",
            json={"email": f"forgot-ip-limit-{index}@example.com"},
        )
        assert response.status_code == 202

    blocked = client.post(
        "/api/v1/auth/password/forgot",
        json={"email": "forgot-ip-limit-final@example.com"},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0



def test_register_ip_rate_limit_aggregates_distinct_emails(client, monkeypatch):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 15, 12, 0, 0, tzinfo=tz or UTC)

    monkeypatch.setattr("sfi_api.rate_limit.datetime", FrozenDateTime)

    for index in range(20):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"register-ip-limit-{index}@example.com",
                "password": "SenhaForte123",
            },
        )
        assert response.status_code == 201

    blocked = client.post(
        "/api/v1/auth/register",
        json={
            "email": "register-ip-limit-final@example.com",
            "password": "SenhaForte123",
        },
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_refresh_ip_rate_limit_aggregates_distinct_tokens(client):
    for index in range(60):
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": f"invalid-refresh-ip-{index}-" + "x" * 48},
        )
        assert response.status_code == 401

    blocked = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "invalid-refresh-ip-final-" + "x" * 48},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
