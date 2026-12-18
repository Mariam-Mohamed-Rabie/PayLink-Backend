
from decimal import Decimal
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PAYLINK_",
        case_sensitive=False,
        extra="ignore",
    )

    jwt_secret: str = "dev-only-change-me-please-32-chars-min"
    jwt_algorithm: str = "HS256"
    jwt_exp_minutes: int = 60
    bcrypt_rounds: int = 12

    db_url: str = (
        "postgresql+asyncpg://paylink:paylink@localhost:5432/paylink"
    )

    test_fail_card_last4: str = "0002"

    basic_daily_limit: Decimal = Decimal("5000.00")
    verified_daily_limit: Decimal = Decimal("30000.00")

    velocity_window_seconds: int = 60
    velocity_payment_limit: int = 5
    velocity_block_minutes: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()
