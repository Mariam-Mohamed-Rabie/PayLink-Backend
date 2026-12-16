
from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    DATABASE_URL: str

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8"
    )
    MIN_PAYMENT_AMOUNT: Decimal = Decimal("5.00")
    MAX_PAYMENT_AMOUNT: Decimal = Decimal("10000.00")
    BASIC_DAILY_LIMIT: Decimal = Decimal("5000.00")
    VERIFIED_DAILY_LIMIT: Decimal = Decimal("30000.00")
    VELOCITY_PAYMENT_LIMIT: int = 5
    VELOCITY_WINDOW_SECONDS: int = 60
    VELOCITY_BLOCK_MINUTES: int = 10

settings = Settings()
