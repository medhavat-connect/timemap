"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import List
from urllib.parse import urlparse

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


SUPPORTED_ASYNC_SCHEMES = (
    "mysql+aiomysql",
    "postgresql+asyncpg",
    "sqlite+aiosqlite",
)


def normalize_async_database_url(url: str) -> str:
    """Normalize standard MySQL/PostgreSQL URLs to their async SQLAlchemy 2.0 drivers."""
    raw = url.strip()
    if raw.startswith("mysql://") or raw.startswith("mysql+pymysql://"):
        raw = "mysql+aiomysql://" + raw.split("://", 1)[1]
    elif raw.startswith("postgres://") or raw.startswith("postgresql://") or raw.startswith("postgresql+psycopg2://"):
        raw = "postgresql+asyncpg://" + raw.split("://", 1)[1]
    elif raw.startswith("sqlite://"):
        raw = "sqlite+aiosqlite://" + raw.split("://", 1)[1]

    scheme = raw.split("://", 1)[0]
    if scheme not in SUPPORTED_ASYNC_SCHEMES:
        raise ValueError(
            f"Unsupported DATABASE_URL driver '{scheme}'. "
            f"Expected one of: {', '.join(SUPPORTED_ASYNC_SCHEMES)}."
        )
    return raw


class Settings(BaseSettings):
    """Timemap runtime settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_NAME: str = "Timemap"
    APP_ENV: str = "production"
    APP_URL: str = "http://localhost:8080"
    ALLOWED_ORIGINS: str = "http://localhost:8080"

    JWT_SECRET_KEY: str = "CHANGE_ME_64_CHAR_RANDOM_HEX_SECRET_FOR_DEV_ONLY_0123456789ABCDEF"
    CSRF_SECRET_KEY: str = "CHANGE_ME_64_CHAR_RANDOM_HEX_CSRF_FOR_DEV_ONLY_0123456789ABCDEF01"

    MEDHAVAT_LICENSE_PUBLIC_KEY: str = ""
    LICENSE_GRACE_DAYS: int = 7

    DATABASE_URL: str = "mysql+aiomysql://timemap_user:StrongPass123!@localhost:3306/timemap"
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    @field_validator("DATABASE_URL")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        return normalize_async_database_url(value)

    @property
    def allowed_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    @property
    def configured_host(self) -> str:
        parsed = urlparse(self.APP_URL)
        return (parsed.hostname or "localhost").lower()

    @property
    def normalized_public_key_pem(self) -> str:
        """Unescape literal '\\n' sequences from single-line .env PEM strings."""
        return self.MEDHAVAT_LICENSE_PUBLIC_KEY.strip().strip('"').strip("'").replace("\\n", "\n")


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
