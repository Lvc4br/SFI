import ipaddress
import re
from functools import lru_cache
from urllib.parse import parse_qs, urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Sistema Financeiro Inteligente"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"
    database_url: str | None = None
    database_runtime_role: str | None = None
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 20
    refresh_token_days: int = 30
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_use_ssl: bool = False
    smtp_starttls: bool = True
    frontend_base_url: str | None = None
    trusted_proxy_ips: str = ""
    session_cookie_secure: bool = False
    session_cookie_samesite: str = "lax"
    session_cookie_domain: str | None = None
    ai_enabled: bool = False
    ai_api_key: str | None = None
    ai_model: str | None = None
    ai_base_url: str = "https://api.openai.com/v1/responses"

    @field_validator("session_cookie_samesite")
    @classmethod
    def validate_session_cookie_samesite(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("SFI_SESSION_COOKIE_SAMESITE deve ser lax, strict ou none.")
        return normalized

    @field_validator("trusted_proxy_ips")
    @classmethod
    def validate_trusted_proxy_ips(cls, value: str) -> str:
        for item in value.split(","):
            network_value = item.strip()
            if network_value:
                network = ipaddress.ip_network(network_value, strict=False)
                if network.prefixlen == 0:
                    raise ValueError(
                        "SFI_TRUSTED_PROXY_IPS não pode confiar em toda a internet."
                    )
        return value

    @property
    def parsed_trusted_proxy_networks(self) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        networks = []
        for item in self.trusted_proxy_ips.split(","):
            value = item.strip()
            if value:
                network = ipaddress.ip_network(value, strict=False)
                if network.prefixlen == 0:
                    raise ValueError("SFI_TRUSTED_PROXY_IPS não pode confiar em toda a internet.")
                networks.append(network)
        return networks

    @model_validator(mode="after")
    def validate_production_settings(self):
        # The field validator parses trusted proxy networks in every environment.
        if self.ai_enabled:
            ai_endpoint = urlsplit(self.ai_base_url)
            if not self.ai_api_key or not self.ai_model:
                raise ValueError(
                    "SFI_AI_API_KEY e SFI_AI_MODEL são obrigatórios "
                    "quando SFI_AI_ENABLED=true."
                )
            if ai_endpoint.scheme != "https" or not ai_endpoint.netloc:
                raise ValueError("SFI_AI_BASE_URL deve usar HTTPS.")
        if self.session_cookie_samesite == "none" and not self.session_cookie_secure:
            raise ValueError("SameSite=None exige cookies Secure.")
        if self.database_runtime_role and not re.fullmatch(
            r"[a-z_][a-z0-9_]*", self.database_runtime_role
        ):
            raise ValueError("SFI_DATABASE_RUNTIME_ROLE contém um identificador inválido.")
        if self.environment.strip().lower() != "production":
            return self
        if not self.database_url:
            raise ValueError("SFI_DATABASE_URL é obrigatória em produção.")
        database = urlsplit(self.database_url)
        if (
            database.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"}
            or not database.hostname
        ):
            raise ValueError("SFI_DATABASE_URL deve apontar para um servidor PostgreSQL.")
        database_options = parse_qs(database.query)
        sslmode = database_options.get("sslmode", [""])[0].lower()
        ssl = database_options.get("ssl", [""])[0].lower()
        if sslmode not in {"require", "verify-ca", "verify-full"} and ssl not in {
            "true",
            "1",
            "require",
        }:
            raise ValueError("SFI_DATABASE_URL deve exigir TLS para PostgreSQL em produção.")
        if not self.session_cookie_secure:
            raise ValueError("SFI_SESSION_COOKIE_SECURE deve ser true em produção.")
        if self.database_runtime_role != "sfi_runtime":
            raise ValueError("SFI_DATABASE_RUNTIME_ROLE deve ser sfi_runtime em produção.")
        if not self.jwt_secret_key or len(self.jwt_secret_key.encode("utf-8")) < 32:
            raise ValueError("SFI_JWT_SECRET_KEY deve ter pelo menos 32 bytes em produção.")
        if self.jwt_algorithm != "HS256":
            raise ValueError("SFI_JWT_ALGORITHM deve ser HS256 em produção.")
        if not all(
            (
                self.smtp_host,
                self.smtp_username,
                self.smtp_password,
                self.smtp_from_email,
                self.frontend_base_url,
            )
        ):
            raise ValueError("Configuração SMTP e URL do frontend são obrigatórias em produção.")
        frontend = urlsplit(self.frontend_base_url or "")
        if (
            frontend.scheme != "https"
            or not frontend.netloc
            or frontend.query
            or frontend.fragment
        ):
            raise ValueError("SFI_FRONTEND_BASE_URL deve ser uma URL HTTPS em produção.")
        if not 1 <= self.smtp_port <= 65535:
            raise ValueError("SFI_SMTP_PORT deve estar entre 1 e 65535.")
        if self.smtp_use_ssl and self.smtp_starttls:
            raise ValueError("Escolha SMTP SSL ou STARTTLS, não ambos.")
        if not self.smtp_use_ssl and not self.smtp_starttls:
            raise ValueError("SMTP deve usar SSL ou STARTTLS em produção.")
        origins = self.parsed_cors_origins
        if not origins or "*" in origins:
            raise ValueError("SFI_CORS_ORIGINS deve listar origens HTTPS explícitas em produção.")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme != "https"
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "Todas as origens CORS devem ser URLs HTTPS explícitas em produção."
                )
        return self

    model_config = SettingsConfigDict(
        env_prefix="SFI_",
        env_file=".env",
        extra="ignore",
    )

    @property
    def parsed_cors_origins(self) -> list[str]:
        return [
            item.strip()
            for item in self.cors_origins.split(",")
            if item.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
