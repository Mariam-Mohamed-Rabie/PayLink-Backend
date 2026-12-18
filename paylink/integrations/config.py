"""Settings for the Biller Integration module.

Same style as paylink/config.py (pydantic-settings, PAYLINK_ prefix) but
kept inside this module so no other module's file has to change.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from paylink.integrations.errors import IntegrationConfigError


class BillerIntegrationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PAYLINK_",
        case_sensitive=False,
        extra="ignore",
    )

    # Max seconds to wait for a live biller before the payment is Unknown.
    biller_timeout_seconds: float = 10.0

    # --- ElectroCo (REST/JSON) ---
    electroco_base_url: str = "http://localhost:8001"
    electroco_api_version: Literal["v1", "v2"] = "v1"
    electroco_signing_secret: SecretStr | None = None  # needed for v2

    # --- AquaCo (SOAP-style XML) ---
    aquaco_base_url: str = "http://localhost:8002"

    # --- TopUpNet (async REST/JSON) ---
    topupnet_base_url: str = "http://localhost:8003"
    topupnet_callback_url: str = "http://localhost:8000/integrations/topupnet/callback"
    topupnet_callback_secret: SecretStr | None = None


@lru_cache
def get_integration_settings() -> BillerIntegrationSettings:
    """Cached accessor. Call .cache_clear() in tests if needed."""
    return BillerIntegrationSettings()


def reveal_secret(secret: SecretStr | None, env_name: str) -> str:
    """Return the secret's value, or fail clearly if it was never set."""
    if secret is None or not secret.get_secret_value():
        raise IntegrationConfigError(f"{env_name} is not set")
    return secret.get_secret_value()
