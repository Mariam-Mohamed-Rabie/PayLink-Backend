"""Unit tests for registry.py: the factory Payment Processing uses."""

from __future__ import annotations

import os
from decimal import Decimal
from uuid import UUID

import httpx
import pytest
from pydantic import SecretStr

from paylink.integrations import registry
from paylink.integrations.adapters.aquaco import AquaCoAdapter
from paylink.integrations.adapters.electroco import ElectroCoAdapter
from paylink.integrations.adapters.topupnet import TopUpNetAdapter
from paylink.integrations.config import BillerIntegrationSettings
from paylink.integrations.errors import IntegrationConfigError, UnknownBillerError
from paylink.integrations.interfaces.biller_adapter import BillerAdapter
from paylink.integrations.registry import get_adapter, get_callback_adapter, supported_billers
from paylink.integrations.schemas.biller_schemas import (
    InquiryRequest,
    InquiryResult,
    PaymentOutcome,
    PaymentRequest,
    PaymentResult,
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings read PAYLINK_* variables: make sure the developer's own do not leak in."""
    for name in list(os.environ):
        if name.upper().startswith("PAYLINK_"):
            monkeypatch.delenv(name)


def settings(**overrides: object) -> BillerIntegrationSettings:
    values: dict[str, object] = {
        "topupnet_callback_secret": SecretStr("callback-secret"),
        "electroco_signing_secret": SecretStr("signing-secret"),
    }
    values.update(overrides)
    return BillerIntegrationSettings(**values)  # type: ignore[arg-type]


def test_supported_billers() -> None:
    assert supported_billers() == ("electroco", "aquaco", "topupnet")


@pytest.mark.parametrize(
    ("code", "cls"),
    [("electroco", ElectroCoAdapter), ("aquaco", AquaCoAdapter), ("topupnet", TopUpNetAdapter)],
)
def test_each_biller_gets_its_adapter(code: str, cls: type) -> None:
    adapter = get_adapter(code, settings=settings())
    assert type(adapter) is cls
    assert isinstance(adapter, BillerAdapter)
    assert adapter.biller_code == code


@pytest.mark.parametrize("code", ["ElectroCo", "  aquaco  ", "TOPUPNET"])
def test_code_is_trimmed_and_case_insensitive(code: str) -> None:
    assert get_adapter(code, settings=settings()).biller_code == code.strip().lower()


@pytest.mark.parametrize("code", ["netco", "", "electro", "unknown"])
def test_unknown_biller(code: str) -> None:
    with pytest.raises(UnknownBillerError):
        get_adapter(code, settings=settings())


def test_electroco_v1_needs_no_secret() -> None:
    adapter = get_adapter("electroco", settings=settings(electroco_signing_secret=None))
    assert isinstance(adapter, ElectroCoAdapter)


def test_electroco_v2_without_a_secret_fails_fast() -> None:
    with pytest.raises(IntegrationConfigError, match="PAYLINK_ELECTROCO_SIGNING_SECRET"):
        get_adapter("electroco", settings=settings(electroco_api_version="v2", electroco_signing_secret=None))


def test_electroco_v2_with_a_secret_works() -> None:
    adapter = get_adapter("electroco", settings=settings(electroco_api_version="v2"))
    assert isinstance(adapter, ElectroCoAdapter)


def test_topupnet_without_a_secret_fails_fast() -> None:
    with pytest.raises(IntegrationConfigError, match="PAYLINK_TOPUPNET_CALLBACK_SECRET"):
        get_adapter("topupnet", settings=settings(topupnet_callback_secret=None))


def test_secrets_are_never_hardcoded_defaults() -> None:
    defaults = BillerIntegrationSettings()
    assert defaults.topupnet_callback_secret is None
    assert defaults.electroco_signing_secret is None


def test_settings_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAYLINK_ELECTROCO_API_VERSION", "v2")
    monkeypatch.setenv("PAYLINK_ELECTROCO_SIGNING_SECRET", "from-env")
    monkeypatch.setenv("PAYLINK_BILLER_TIMEOUT_SECONDS", "3")
    loaded = BillerIntegrationSettings()
    assert loaded.electroco_api_version == "v2"
    assert loaded.biller_timeout_seconds == 3
    assert isinstance(get_adapter("electroco", settings=loaded), ElectroCoAdapter)
    assert "from-env" not in repr(loaded)  # SecretStr hides it from logs


def test_the_injected_http_client_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    adapter = get_adapter("aquaco", settings=settings(), client=client)
    assert adapter._client is client  # noqa: SLF001 - checking the wiring is the point


def test_the_configured_timeout_reaches_the_adapter() -> None:
    adapter = get_adapter("aquaco", settings=settings(biller_timeout_seconds=7))
    assert adapter._timeout == 7  # noqa: SLF001


def test_callback_adapter_for_topupnet() -> None:
    assert isinstance(get_callback_adapter("topupnet", settings=settings()), TopUpNetAdapter)


@pytest.mark.parametrize("code", ["aquaco", "electroco"])
def test_billers_without_callbacks_are_refused(code: str) -> None:
    with pytest.raises(UnknownBillerError):
        get_callback_adapter(code, settings=settings())


@pytest.mark.asyncio
async def test_hard_case_8_a_new_biller_needs_only_an_adapter_and_one_registry_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NFR-4: no code outside the integration module changes when a biller is added."""

    class NewBillerAdapter(BillerAdapter):
        biller_code = "newbiller"

        async def inquire(self, request: InquiryRequest) -> InquiryResult:
            return InquiryResult(self.biller_code, amount_due=Decimal("10.00"))

        async def pay(self, request: PaymentRequest) -> PaymentResult:
            return PaymentResult(request.payment_ref, self.biller_code, PaymentOutcome.CONFIRMED)

        async def query_status(self, payment_ref: UUID) -> PaymentResult:
            return PaymentResult(payment_ref, self.biller_code, PaymentOutcome.UNKNOWN)

    monkeypatch.setitem(registry._FACTORIES, "newbiller", lambda s, c: NewBillerAdapter())  # noqa: SLF001

    adapter = get_adapter("newbiller", settings=settings())
    result = await adapter.inquire(InquiryRequest("newbiller", "x", {}))
    assert result.amount_due == Decimal("10.00")
    assert "newbiller" in supported_billers()
