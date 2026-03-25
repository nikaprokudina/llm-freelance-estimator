"""Централизованные настройки из окружения (Docker и локальный запуск)."""
import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql+asyncpg://localhost/presale"

    sentry_dsn: str | None = None
    sentry_environment: str = "development"

    metrics_enabled: bool = True
    worker_metrics_port: int = 9091

    # env: COST_PER_1K_TOKENS_USD
    cost_per_1k_tokens_usd: float = 0.005


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_sync_database_url() -> str:
    """URL для psycopg2 (sync) из asyncpg-строки."""
    url = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://localhost/presale",
    )
    if url.startswith("postgresql+asyncpg://"):
        return url.replace("postgresql+asyncpg://", "postgresql://", 1)
    return url
