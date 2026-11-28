from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Sistema Financeiro Inteligente"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"
    database_url: str | None = None
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 20
    refresh_token_days: int = 30

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.environment.strip().lower() != "production":
            return self
        if not self.database_url:
            raise ValueError("SFI_DATABASE_URL é obrigatória em produção.")
        if not self.jwt_secret_key or len(self.jwt_secret_key.encode("utf-8")) < 32:
            raise ValueError("SFI_JWT_SECRET_KEY deve ter pelo menos 32 bytes em produção.")
        if self.jwt_algorithm != "HS256":
            raise ValueError("SFI_JWT_ALGORITHM deve ser HS256 em produção.")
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
