"""Adapter factory: the single entry point Payment Processing uses.

    from paylink.integrations.registry import get_adapter

    adapter = get_adapter("electroco")        # code from the Biller Catalog
    result = await adapter.pay(payment_request)

Adding a new biller (hard case #8 / NFR-4) means: one new adapter file and
one new line in ``_FACTORIES``. No other module changes.

Settings are read from the environment (PAYLINK_* variables, see
paylink/integrations/config.py) so no adapter holds a URL or secret itself.
"""

from __future__ import annotations

from collections.abc import Callable

import httpx

from paylink.integrations.adapters.aquaco import AquaCoAdapter
from paylink.integrations.adapters.electroco import ElectroCoAdapter
from paylink.integrations.adapters.topupnet import TopUpNetAdapter
from paylink.integrations.config import (
    BillerIntegrationSettings,
    get_integration_settings,
    reveal_secret,
)
from paylink.integrations.errors import UnknownBillerError
from paylink.integrations.interfaces.biller_adapter import BillerAdapter, CallbackCapableAdapter
from paylink.integrations.utils.request_signer import HmacSha256Signer

AdapterFactory = Callable[[BillerIntegrationSettings, httpx.AsyncClient | None], BillerAdapter]


def _build_electroco(settings: BillerIntegrationSettings, client: httpx.AsyncClient | None) -> BillerAdapter:
    signer = None
    if settings.electroco_api_version == "v2":
        secret = reveal_secret(settings.electroco_signing_secret, "PAYLINK_ELECTROCO_SIGNING_SECRET")
        signer = HmacSha256Signer(secret)
    return ElectroCoAdapter(
        base_url=settings.electroco_base_url,
        timeout=settings.biller_timeout_seconds,
        api_version=settings.electroco_api_version,
        signer=signer,
        client=client,
    )


def _build_aquaco(settings: BillerIntegrationSettings, client: httpx.AsyncClient | None) -> BillerAdapter:
    return AquaCoAdapter(
        base_url=settings.aquaco_base_url,
        timeout=settings.biller_timeout_seconds,
        client=client,
    )


def _build_topupnet(settings: BillerIntegrationSettings, client: httpx.AsyncClient | None) -> BillerAdapter:
    return TopUpNetAdapter(
        base_url=settings.topupnet_base_url,
        timeout=settings.biller_timeout_seconds,
        callback_url=settings.topupnet_callback_url,
        callback_secret=reveal_secret(settings.topupnet_callback_secret, "PAYLINK_TOPUPNET_CALLBACK_SECRET"),
        client=client,
    )


# biller code (as in the Biller Catalog) -> function that builds its adapter
_FACTORIES: dict[str, AdapterFactory] = {
    "electroco": _build_electroco,
    "aquaco": _build_aquaco,
    "topupnet": _build_topupnet,
}


def supported_billers() -> tuple[str, ...]:
    """Biller codes that have an adapter."""
    return tuple(_FACTORIES)


def get_adapter(
    biller_code: str,
    *,
    settings: BillerIntegrationSettings | None = None,
    client: httpx.AsyncClient | None = None,
) -> BillerAdapter:
    """Return the adapter for ``biller_code``.

    ``settings`` and ``client`` are for tests (inject your own); normal code
    passes neither. Raises UnknownBillerError for a code with no adapter, and
    IntegrationConfigError if a required secret is not set.
    """
    factory = _FACTORIES.get(biller_code.strip().lower())
    if factory is None:
        raise UnknownBillerError(f"no adapter for biller {biller_code!r}")
    return factory(settings or get_integration_settings(), client)


def get_callback_adapter(
    biller_code: str,
    *,
    settings: BillerIntegrationSettings | None = None,
    client: httpx.AsyncClient | None = None,
) -> CallbackCapableAdapter:
    """Like get_adapter, for the code that receives callbacks (TopUpNet)."""
    adapter = get_adapter(biller_code, settings=settings, client=client)
    if not isinstance(adapter, CallbackCapableAdapter):
        raise UnknownBillerError(f"biller {biller_code!r} does not send callbacks")
    return adapter
