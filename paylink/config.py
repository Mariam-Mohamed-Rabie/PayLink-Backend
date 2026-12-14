"""Application settings. Reads from PAYLINK_* env vars."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PAYLINK_", case_sensitive=False, extra="ignore"
    )

    jwt_secret: str = "dev-only-change-me-please-32-chars-min"
    jwt_algorithm: str = "HS256"
    jwt_exp_minutes: int = 60
    bcrypt_rounds: int = 12

    db_url: str = (
        "postgresql+asyncpg://paylink:paylink@localhost:5432/paylink"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
