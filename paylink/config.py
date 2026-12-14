"""Application settings.

Reads from PAYLINK_* environment variables. Use get_settings() which is
cached (lru_cache) so the same Settings instance is reused across requests.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PAYLINK_",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Auth ---
    jwt_secret: str = "dev-only-change-me-please-32-chars-min"
    jwt_algorithm: str = "HS256"
    jwt_exp_minutes: int = 60
    bcrypt_rounds: int = 12

    # --- Database ---
    # Used by app.py lifespan via os.environ["PAYLINK_DB_URL"] fallback.
    # Kept here too so tests can override it via Settings(...).
    db_url: str = "postgresql+asyncpg://paylink:paylink@localhost:5432/paylink"

    # --- Top-up demo/test hooks ---
    # Card numbers whose last 4 digits match this value fail with
    # "test card declined" (see topup/service.py).
    test_fail_card_last4: str = "0002"


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor. Call .cache_clear() in tests if needed."""
    return Settings()
