"""AquaCo adapter against the REAL AquaCo mock server, over HTTP."""

from __future__ import annotations

import time
from decimal import Decimal
from uuid import uuid4

import pytest

from paylink.integrations.registry import get_adapter
from paylink.integrations.schemas.biller_schemas import ErrorCode, InquiryRequest, PaymentOutcome

pytestmark = pytest.mark.asyncio


def inquiry(account: str) -> InquiryRequest:
    return InquiryRequest("aquaco", "water", {"account_number": account})


async def test_inquiry_returns_the_bill(make_settings) -> None:
    result = await get_adapter("aquaco", settings=make_settings()).inquire(inquiry("778899"))
    assert result.ok
    assert result.amount_due == Decimal("120.50")
    assert result.biller_reference == "AQ-BILL-778899"


@pytest.mark.parametrize(
    ("account", "expected"),
    [
        ("404404", ErrorCode.CUSTOMER_NOT_FOUND),
        ("000000", ErrorCode.NO_PAYABLE_BILL),
        ("500500", ErrorCode.BILLER_UNAVAILABLE),
    ],
)
async def test_inquiry_scenarios(make_settings, account, expected) -> None:
    result = await get_adapter("aquaco", settings=make_settings()).inquire(inquiry(account))
    assert result.error is not None
    assert result.error.code is expected


async def test_xml_looking_account_number_is_rejected_before_sending(make_settings) -> None:
    result = await get_adapter("aquaco", settings=make_settings()).inquire(inquiry("<x>&"))
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_INPUT


async def test_payment_is_confirmed_and_can_be_queried(make_settings, make_payment) -> None:
    adapter = get_adapter("aquaco", settings=make_settings())
    payment = make_payment("aquaco", "120.50", account_number="778899")

    paid = await adapter.pay(payment)
    assert paid.outcome is PaymentOutcome.CONFIRMED
    assert paid.biller_reference

    status = await adapter.query_status(payment.payment_ref)
    assert status.outcome is PaymentOutcome.CONFIRMED
    assert status.biller_reference == paid.biller_reference


async def test_paying_less_than_the_bill_is_fine(make_settings, make_payment) -> None:
    result = await get_adapter("aquaco", settings=make_settings()).pay(
        make_payment("aquaco", "50.00", account_number="778899")
    )
    assert result.outcome is PaymentOutcome.CONFIRMED


async def test_hard_case_3_paying_more_than_the_bill_is_refused(make_settings, make_payment) -> None:
    adapter = get_adapter("aquaco", settings=make_settings())
    payment = make_payment("aquaco", "200.00", account_number="778899")

    result = await adapter.pay(payment)
    assert result.outcome is PaymentOutcome.REFUSED  # Failed, and the held money is released
    assert result.error is not None
    assert result.error.code is ErrorCode.AMOUNT_MISMATCH

    status = await adapter.query_status(payment.payment_ref)
    assert status.outcome is PaymentOutcome.UNKNOWN  # AquaCo never recorded it


async def test_declined_payment_is_refused(make_settings, make_payment) -> None:
    result = await get_adapter("aquaco", settings=make_settings()).pay(
        make_payment("aquaco", "50.00", account_number="999999")
    )
    assert result.outcome is PaymentOutcome.REFUSED
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_REFUSED


async def test_internal_error_while_paying_is_unknown(make_settings, make_payment) -> None:
    result = await get_adapter("aquaco", settings=make_settings()).pay(
        make_payment("aquaco", "50.00", account_number="500500")
    )
    assert result.outcome is PaymentOutcome.UNKNOWN


async def test_sending_the_same_payment_twice_does_not_charge_twice(make_settings, make_payment) -> None:
    adapter = get_adapter("aquaco", settings=make_settings())
    payment = make_payment("aquaco", "50.00", account_number="778899")

    first = await adapter.pay(payment)
    second = await adapter.pay(payment)
    assert first.outcome is second.outcome is PaymentOutcome.CONFIRMED
    assert first.biller_reference == second.biller_reference


async def test_query_status_of_a_payment_the_biller_never_saw(make_settings) -> None:
    result = await get_adapter("aquaco", settings=make_settings()).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is None


async def test_answer_that_is_not_xml(make_settings, make_payment, configure_mock, mock_env) -> None:
    configure_mock(mock_env.aquaco_url, mode="malformed")
    result = await get_adapter("aquaco", settings=make_settings()).pay(
        make_payment("aquaco", "50.00", account_number="778899")
    )
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


async def test_http_503_on_inquiry(make_settings, configure_mock, mock_env) -> None:
    configure_mock(mock_env.aquaco_url, mode="unavailable")
    result = await get_adapter("aquaco", settings=make_settings()).inquire(inquiry("778899"))
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_UNAVAILABLE


async def test_aquaco_is_slow_but_within_the_timeout(make_settings, configure_mock, mock_env) -> None:
    """The brief says AquaCo answers in 2 to 4 seconds: that must still work with the 10 s timeout."""
    configure_mock(mock_env.aquaco_url, delay_seconds=2)
    started = time.monotonic()
    result = await get_adapter("aquaco", settings=make_settings(timeout=10)).inquire(inquiry("778899"))
    assert result.ok
    assert time.monotonic() - started >= 1.9


async def test_slow_biller_gives_unknown_on_payment(make_settings, make_payment, configure_mock, mock_env) -> None:
    configure_mock(mock_env.aquaco_url, delay_seconds=2)
    result = await get_adapter("aquaco", settings=make_settings(timeout=0.5)).pay(
        make_payment("aquaco", "50.00", account_number="778899")
    )
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.TIMEOUT
