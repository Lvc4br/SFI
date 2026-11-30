import hashlib
import hmac
import secrets

from sfi_api.config import get_settings


def create_csrf_token() -> str:
    """Create a signed double-submit token; the nonce is safe to expose in a cookie."""
    nonce = secrets.token_urlsafe(32)
    signature = hmac.new(
        _csrf_secret(),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{signature}"


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    """Require an exact cookie/header match and a valid HMAC signature."""
    if not cookie_token or not header_token:
        return False
    if not hmac.compare_digest(cookie_token, header_token):
        return False
    try:
        nonce, supplied_signature = cookie_token.rsplit(".", 1)
    except ValueError:
        return False
    if not nonce or not supplied_signature:
        return False
    expected_signature = hmac.new(
        _csrf_secret(),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_signature, supplied_signature)


def _csrf_secret() -> bytes:
    secret = get_settings().jwt_secret_key
    if not secret or len(secret.encode("utf-8")) < 32:
        raise RuntimeError("SFI_JWT_SECRET_KEY deve ter pelo menos 32 bytes.")
    return hashlib.sha256(b"sfi-browser-csrf-v1:" + secret.encode("utf-8")).digest()
