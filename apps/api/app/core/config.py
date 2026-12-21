"""Configuration de l'API, lue depuis l'environnement (fichier .env à la racine du dépôt)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = Field(default="development")
    database_url: str
    database_owner_url: str | None = None
    db_app_role: str = "cod_app"

    auth_jwt_secret: str | None = None
    auth_jwks_url: str | None = None
    auth_jwt_issuer: str
    auth_jwt_audience: str = "authenticated"
    auth_admin_url: str | None = None

    cors_origins: str = "http://localhost:3000"

    @field_validator("auth_jwt_secret", "auth_jwks_url", "database_owner_url", mode="before")
    @classmethod
    def _empty_to_none(cls, v: str | None) -> str | None:
        return v or None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate_security(self) -> None:
        if not self.auth_jwt_secret and not self.auth_jwks_url:
            raise RuntimeError("AUTH_JWT_SECRET ou AUTH_JWKS_URL doit être défini.")
        if self.auth_jwt_secret and len(self.auth_jwt_secret) < 32:
            raise RuntimeError("AUTH_JWT_SECRET doit contenir au moins 32 caractères.")
        if self.is_production and any(o.startswith("http://") for o in self.cors_origin_list):
            raise RuntimeError("CORS_ORIGINS doit être en HTTPS en production.")


@lru_cache
def get_settings() -> Settings:
    s = Settings()  # type: ignore[call-arg]
    s.validate_security()
    return s
