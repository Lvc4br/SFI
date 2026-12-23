import pytest

from sfi_api.config import Settings


def test_production_settings_accept_explicit_https_origins():
    settings = Settings(
        environment="production",
        session_cookie_secure=True,
        database_url="postgresql+asyncpg://user:pass@db.example.com/sfi?sslmode=require",
        database_runtime_role="sfi_runtime",
        jwt_secret_key="production-secret-key-with-more-than-32-bytes",
        cors_origins="https://sfi.example.com,https://app.example.com",
        smtp_host="smtp.example.com",
        smtp_username="sfi",
        smtp_password="test-smtp-password",
        smtp_from_email="no-reply@sfi.example.com",
        frontend_base_url="https://sfi.example.com",
    )
    assert settings.environment == "production"
    assert settings.parsed_cors_origins == [
        "https://sfi.example.com",
        "https://app.example.com",
    ]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        (
            {"session_cookie_secure": False},
            "SFI_SESSION_COOKIE_SECURE deve ser true em produção",
        ),
        (
            {"database_url": None},
            "SFI_DATABASE_URL é obrigatória",
        ),
        (
            {"database_runtime_role": None},
            "SFI_DATABASE_RUNTIME_ROLE deve ser sfi_runtime",
        ),
        (
            {"database_url": "sqlite:///sfi.db"},
            "SFI_DATABASE_URL deve apontar para um servidor PostgreSQL",
        ),
        (
            {"database_url": "postgresql+asyncpg://user:pass@db.example.com/sfi"},
            "SFI_DATABASE_URL deve exigir TLS",
        ),
        (
            {"database_runtime_role": "sfi_runtime;DROP"},
            "SFI_DATABASE_RUNTIME_ROLE contém um identificador inválido",
        ),
        (
            {"jwt_secret_key": "curta"},
            "SFI_JWT_SECRET_KEY deve ter pelo menos 32 bytes",
        ),
        (
            {"cors_origins": "*"},
            "SFI_CORS_ORIGINS deve listar origens HTTPS explícitas",
        ),
        (
            {"cors_origins": "http://sfi.example.com"},
            "Todas as origens CORS devem ser URLs HTTPS explícitas",
        ),
        (
            {"cors_origins": "https://sfi.example.com/"},
            "Todas as origens CORS devem ser URLs HTTPS explícitas",
        ),
        (
            {"jwt_algorithm": "HS512"},
            "SFI_JWT_ALGORITHM deve ser HS256",
        ),
        (
            {"smtp_host": None},
            "Configuração SMTP e URL do frontend são obrigatórias",
        ),
        (
            {"frontend_base_url": "http://sfi.example.com"},
            "SFI_FRONTEND_BASE_URL deve ser uma URL HTTPS",
        ),
        (
            {"smtp_use_ssl": True},
            "Escolha SMTP SSL ou STARTTLS, não ambos",
        ),
        (
            {"smtp_starttls": False},
            "SMTP deve usar SSL ou STARTTLS em produção",
        ),
    ],
)
def test_production_settings_reject_unsafe_configuration(overrides, message):
    values = {
        "environment": "production",
        "session_cookie_secure": True,
        "database_url": "postgresql+asyncpg://user:pass@db.example.com/sfi?sslmode=require",
        "database_runtime_role": "sfi_runtime",
        "jwt_secret_key": "production-secret-key-with-more-than-32-bytes",
        "cors_origins": "https://sfi.example.com",
        "smtp_host": "smtp.example.com",
        "smtp_username": "sfi",
        "smtp_password": "test-smtp-password",
        "smtp_from_email": "no-reply@sfi.example.com",
        "frontend_base_url": "https://sfi.example.com",
        **overrides,
    }
    with pytest.raises(ValueError, match=message):
        Settings(**values)


def test_development_settings_keep_local_defaults():
    settings = Settings()
    assert settings.environment == "development"
    assert settings.storage_endpoint_url is None
    assert settings.storage_region == "us-east-1"
    assert settings.parsed_cors_origins == ["http://localhost:5173"]



def test_samesite_none_requires_secure_cookie():
    with pytest.raises(ValueError, match="SameSite=None exige cookies Secure"):
        Settings(session_cookie_samesite="none")


def test_samesite_none_accepts_secure_cookie():
    settings = Settings(session_cookie_samesite="NONE", session_cookie_secure=True)
    assert settings.session_cookie_samesite == "none"


def test_quote_adapter_mode_defaults_to_disabled():
    assert Settings().quote_adapter_mode == "disabled"


def test_quote_adapter_mode_is_normalized_and_validated():
    assert Settings(quote_adapter_mode=" SANDBOX ").quote_adapter_mode == "sandbox"
    with pytest.raises(ValueError, match="SFI_QUOTE_ADAPTER_MODE"):
        Settings(quote_adapter_mode="live")


def test_production_requires_quote_adapters_to_remain_disabled():
    with pytest.raises(ValueError, match="SFI_QUOTE_ADAPTER_MODE"):
        Settings(
            environment="production",
            quote_adapter_mode="sandbox",
            session_cookie_secure=True,
            database_url="postgresql+asyncpg://user:pass@db.example.com/sfi?sslmode=require",
            database_runtime_role="sfi_runtime",
            jwt_secret_key="production-secret-key-with-more-than-32-bytes",
            cors_origins="https://sfi.example.com",
            smtp_host="smtp.example.com",
            smtp_username="sfi",
            smtp_password="test-smtp-password",
            smtp_from_email="no-reply@sfi.example.com",
            frontend_base_url="https://sfi.example.com",
        )


def _valid_staging_settings(**overrides):
    values = {
        "environment": "staging",
        "session_cookie_secure": True,
        "database_url": "postgresql+asyncpg://user:pass@staging-db.example.com/sfi?sslmode=require",
        "database_runtime_role": "sfi_runtime",
        "jwt_secret_key": "staging-secret-key-with-more-than-32-bytes",
        "cors_origins": "https://staging.sfi.example.com",
        "frontend_base_url": "https://staging.sfi.example.com",
        # TEST-NET fixture only; never use this reserved range as a real proxy CIDR.
        "trusted_proxy_ips": "192.0.2.0/24",
        "smtp_host": "smtp.sandbox.example.com",
        "smtp_username": "sfi-staging",
        "smtp_password": "staging-smtp-password",
        "smtp_from_email": "no-reply@staging.sfi.example.com",
        "storage_endpoint_url": "https://storage.sandbox.example.com",
        "storage_bucket": "sfi-staging-private",
        "storage_region": "us-east-1",
        "storage_access_key_id": "staging-storage-key",
        "storage_secret_access_key": "staging-storage-secret",
        **overrides,
    }
    return Settings(**values)


def test_staging_settings_accept_isolated_secure_configuration():
    settings = _valid_staging_settings()
    assert settings.environment == "staging"
    assert settings.session_cookie_secure is True
    assert settings.database_runtime_role == "sfi_runtime"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"session_cookie_secure": False}, "SFI_SESSION_COOKIE_SECURE deve ser true em staging"),
        ({"database_url": None}, "SFI_DATABASE_URL é obrigatória em staging"),
        (
            {"database_url": "postgresql+asyncpg://user:pass@staging-db.example.com/sfi"},
            "SFI_DATABASE_URL deve exigir TLS em staging",
        ),
        ({"database_url": "sqlite:///staging.db"}, "SFI_DATABASE_URL deve apontar para PostgreSQL"),
        ({"database_runtime_role": "sfi_owner"}, "SFI_DATABASE_RUNTIME_ROLE deve ser sfi_runtime em staging"),
        ({"jwt_secret_key": "short"}, "SFI_JWT_SECRET_KEY deve ter pelo menos 32 bytes em staging"),
        ({"jwt_algorithm": "HS512"}, "SFI_JWT_ALGORITHM deve ser HS256 em staging"),
        ({"cors_origins": "*"}, "SFI_CORS_ORIGINS deve listar origens HTTPS explícitas em staging"),
        ({"cors_origins": "http://staging.sfi.example.com"}, "Todas as origens CORS devem ser URLs HTTPS explícitas em staging"),
        ({"frontend_base_url": "http://staging.sfi.example.com"}, "SFI_FRONTEND_BASE_URL deve ser uma URL HTTPS em staging"),
        ({"quote_adapter_mode": "sandbox"}, "SFI_QUOTE_ADAPTER_MODE deve permanecer disabled em staging"),
        ({"pdf_import_enabled": True}, "SFI_PDF_IMPORT_ENABLED deve permanecer false em staging até homologação completa"),
        ({"trusted_proxy_ips": ""}, "SFI_TRUSTED_PROXY_IPS deve listar CIDRs oficiais do proxy em staging"),
        ({"trusted_proxy_ips": "   "}, "SFI_TRUSTED_PROXY_IPS deve listar CIDRs oficiais do proxy em staging"),
        ({"trusted_proxy_ips": "192.0.2.0/24,"}, "SFI_TRUSTED_PROXY_IPS contém uma entrada CIDR vazia"),
        ({"trusted_proxy_ips": "0.0.0.0/0"}, "SFI_TRUSTED_PROXY_IPS não pode confiar em toda a internet"),
        ({"smtp_host": None}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_username": None}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_password": None}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_from_email": None}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_host": "   "}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_username": "  "}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_password": " "}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_from_email": " "}, "Configuração SMTP sandbox é obrigatória em staging"),
        ({"smtp_port": 0}, "SFI_SMTP_PORT deve estar entre 1 e 65535"),
        ({"smtp_use_ssl": True}, "Escolha SMTP SSL ou STARTTLS, não ambos"),
        ({"smtp_starttls": False}, "SMTP deve usar SSL ou STARTTLS em staging"),
        ({"storage_endpoint_url": None}, "Storage privado exclusivo é obrigatório em staging"),
        ({"storage_bucket": None}, "Storage privado exclusivo é obrigatório em staging"),
        ({"storage_region": " "}, "Storage privado exclusivo é obrigatório em staging"),
        ({"storage_access_key_id": None}, "Storage privado exclusivo é obrigatório em staging"),
        ({"storage_secret_access_key": None}, "Storage privado exclusivo é obrigatório em staging"),
        ({"storage_endpoint_url": "http://storage.sandbox.example.com"}, "SFI_STORAGE_ENDPOINT_URL deve usar HTTPS em staging e produção"),
    ],
)
def test_staging_settings_reject_unsafe_configuration(overrides, message):
    with pytest.raises(ValueError, match=message):
        _valid_staging_settings(**overrides)
