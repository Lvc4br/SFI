from sfi_api.config import Settings
from sfi_api.session_security import create_csrf_token, verify_csrf_token


def test_csrf_token_round_trip(monkeypatch):
    settings = Settings(jwt_secret_key="x" * 40)
    monkeypatch.setattr("sfi_api.session_security.get_settings", lambda: settings)
    token = create_csrf_token()
    assert verify_csrf_token(token, token)


def test_csrf_rejects_missing_or_mismatched_tokens(monkeypatch):
    settings = Settings(jwt_secret_key="x" * 40)
    monkeypatch.setattr("sfi_api.session_security.get_settings", lambda: settings)
    token = create_csrf_token()
    assert not verify_csrf_token(None, token)
    assert not verify_csrf_token(token, None)
    assert not verify_csrf_token(token, token + "tampered")
    assert not verify_csrf_token("forged.signature", "forged.signature")


def test_csrf_tokens_are_bound_to_the_configured_secret(monkeypatch):
    first = Settings(jwt_secret_key="a" * 40)
    second = Settings(jwt_secret_key="b" * 40)
    monkeypatch.setattr("sfi_api.session_security.get_settings", lambda: first)
    token = create_csrf_token()
    monkeypatch.setattr("sfi_api.session_security.get_settings", lambda: second)
    assert not verify_csrf_token(token, token)
