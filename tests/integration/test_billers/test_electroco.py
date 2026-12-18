"""ElectroCo adapter against the REAL ElectroCo mock server, over HTTP."""

from __future__ import annotations

import time
from decimal import Decimal
from uuid import uuid4

import pytest

from paylink.integrations.registry import get_adapter
from paylink.integrations.schemas.biller_schemas import ErrorCode, InquiryRequest, PaymentOutcome

pytestmark = pytest.mark.asyncio

INQUIRY = InquiryRequest("electroco", "electricity", {"meter_number": "123456"})


@pytest.fixture(params=["v1", "v2"])
def version(request: pytest.FixtureRequest) -> str:
    """Every test below runs against both API versions (the v2 change request)."""
    return request.param


async def test_inquiry_returns_the_bill(make_settings, version) -> None:
    result = await get_adapter("electroco", settings=make_settings(version)).inquire(INQUIRY)
    assert result.ok
    assert result.amount_due == Decimal("350.00")  # v2 sends 35000 piasters: converted back
    assert result.biller_reference == "EC-BILL-123456"


@pytest.mark.parametrize(
    ("meter", "expected"),
    [
        ("404404", ErrorCode.CUSTOMER_NOT_FOUND),
        ("000000", ErrorCode.NO_PAYABLE_BILL),
        ("500500", ErrorCode.BILLER_UNAVAILABLE),
    ],
)
async def test_inquiry_scenarios(make_settings, version, meter, expected) -> None:
    result = await get_adapter("electroco", settings=make_settings(version)).inquire(
        InquiryRequest("electroco", "electricity", {"meter_number": meter})
    )
    assert result.error is not None
    assert result.error.code is expected


async def test_payment_is_confirmed_and_can_be_queried(make_settings, make_payment, version) -> None:
    adapter = get_adapter("electroco", settings=make_settings(version))
    payment = make_payment("electroco", "350.50", meter_number="123456")

    paid = await adapter.pay(payment)
    assert paid.outcome is PaymentOutcome.CONFIRMED
    assert paid.biller_reference

    status = await adapter.query_status(payment.payment_ref)
    assert status.outcome is PaymentOutcome.CONFIRMED
    assert status.biller_reference == paid.biller_reference


async def test_sending_the_same_payment_twice_does_not_charge_twice(make_settings, make_payment, version) -> None:
    adapter = get_adapter("electroco", settings=make_settings(version))
    payment = make_payment("electroco", "50.00", meter_number="123456")

    first = await adapter.pay(payment)
    second = await adapter.pay(payment)
    assert first.outcome is second.outcome is PaymentOutcome.CONFIRMED
    assert first.biller_reference == second.biller_reference  # same transaction, not a new one


async def test_same_reference_with_other_data_is_not_accepted(make_settings, make_payment, version) -> None:
    adapter = get_adapter("electroco", settings=make_settings(version))
    payment = make_payment("electroco", "50.00", meter_number="123456")
    await adapter.pay(payment)

    other = make_payment("electroco", "75.00", meter_number="123456")
    clash = type(other)(payment.payment_ref, "electroco", "service", other.amount, other.inputs)
    result = await adapter.pay(clash)
    # The biller says "duplicate reference". We cannot be sure what happened: UNKNOWN, never REFUSED.
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.DUPLICATE_REFERENCE


async def test_declined_payment_is_refused(make_settings, make_payment, version) -> None:
    result = await get_adapter("electroco", settings=make_settings(version)).pay(
        make_payment("electroco", "50.00", meter_number="999999")
    )
    assert result.outcome is PaymentOutcome.REFUSED
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_REFUSED


async def test_biller_crash_while_paying_is_unknown_not_refused(make_settings, make_payment, version) -> None:
    result = await get_adapter("electroco", settings=make_settings(version)).pay(
        make_payment("electroco", "50.00", meter_number="500500")
    )
    assert result.outcome is PaymentOutcome.UNKNOWN


async def test_query_status_of_a_payment_the_biller_never_saw(make_settings, version) -> None:
    result = await get_adapter("electroco", settings=make_settings(version)).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN  # "no record" is never turned into a failure
    assert result.error is None


async def test_biller_that_is_down_on_inquiry(make_settings, configure_mock, mock_env, version) -> None:
    configure_mock(mock_env.electroco_url, mode="unavailable")
    result = await get_adapter("electroco", settings=make_settings(version)).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_UNAVAILABLE


async def test_biller_that_sends_garbage_while_paying(
    make_settings, make_payment, configure_mock, mock_env, version
) -> None:
    configure_mock(mock_env.electroco_url, mode="malformed")
    result = await get_adapter("electroco", settings=make_settings(version)).pay(
        make_payment("electroco", "50.00", meter_number="123456")
    )
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


# --- v2 only: signing ---------------------------------------------------------------------------

async def test_v2_with_the_wrong_signing_secret_is_rejected(make_settings, make_payment) -> None:
    adapter = get_adapter("electroco", settings=make_settings("v2", signing_secret="not-the-right-secret"))

    inquiry = await adapter.inquire(INQUIRY)
    assert inquiry.error is not None
    assert inquiry.error.code is ErrorCode.AUTH_FAILED

    paid = await adapter.pay(make_payment("electroco", "50.00", meter_number="123456"))
    assert paid.outcome is PaymentOutcome.REFUSED  # the biller rejected it before processing anything
    assert paid.error is not None
    assert paid.error.code is ErrorCode.AUTH_FAILED


# --- timeouts (hard case #2) --------------------------------------------------------------------

async def test_slow_biller_gives_unknown_quickly(make_settings, make_payment, configure_mock, mock_env) -> None:
    """The mock answers after 2 s, the adapter waits at most 0.5 s."""
    configure_mock(mock_env.electroco_url, delay_seconds=2)
    adapter = get_adapter("electroco", settings=make_settings("v2", timeout=0.5))

    started = time.monotonic()
    result = await adapter.pay(make_payment("electroco", "50.00", meter_number="123456"))
    elapsed = time.monotonic() - started

    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.TIMEOUT
    assert elapsed < 1.5


async def test_hard_case_2_biller_answers_after_12_seconds(
    make_settings, make_payment, configure_mock, mock_env
) -> None:
    """The brief's own scenario with the real numbers: 12 s answer, default 10 s timeout. Takes about 10 s."""
    configure_mock(mock_env.electroco_url, delay_seconds=12)
    adapter = get_adapter("electroco", settings=make_settings("v1", timeout=10.0))

    started = time.monotonic()
    result = await adapter.pay(make_payment("electroco", "50.00", meter_number="123456"))
    elapsed = time.monotonic() - started

    assert result.outcome is PaymentOutcome.UNKNOWN  # not Failed, not Completed
    assert result.error is not None
    assert result.error.code is ErrorCode.TIMEOUT
    assert 9.5 < elapsed < 11.5


# --- nobody home --------------------------------------------------------------------------------

async def test_connection_refused_means_the_request_never_left(make_settings, make_payment) -> None:
    settings = make_settings().model_copy(update={"electroco_base_url": "http://127.0.0.1:9"})  # nothing listens
    adapter = get_adapter("electroco", settings=settings)

    paid = await adapter.pay(make_payment("electroco", "50.00", meter_number="123456"))
    assert paid.outcome is PaymentOutcome.REFUSED  # safe: no money can have moved
    assert paid.error is not None
    assert paid.error.code is ErrorCode.BILLER_UNAVAILABLE

    inquiry = await adapter.inquire(INQUIRY)
    assert inquiry.error is not None
    assert inquiry.error.code is ErrorCode.BILLER_UNAVAILABLE
