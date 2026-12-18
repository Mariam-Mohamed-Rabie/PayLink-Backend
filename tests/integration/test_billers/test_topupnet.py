"""TopUpNet adapter against the REAL TopUpNet mock server, including its callbacks."""

from __future__ import annotations

import asyncio
from decimal import Decimal

import pytest

from paylink.integrations.errors import CallbackAuthError, CallbackPayloadError
from paylink.integrations.registry import get_callback_adapter
from paylink.integrations.schemas.biller_schemas import ErrorCode, InquiryRequest, PaymentOutcome

pytestmark = pytest.mark.asyncio

PHONE = "01012345678"


async def test_inquiry_only_validates_and_echoes_the_amount(make_settings) -> None:
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    request = InquiryRequest("topupnet", "mobile_topup", {"phone_number": PHONE}, Decimal("50.00"))
    result = await adapter.inquire(request)
    assert result.ok
    assert result.amount_due == Decimal("50.00")


async def test_payment_is_accepted_then_confirmed_by_callback(make_settings, make_payment, wait_for_callback) -> None:
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    payment = make_payment("topupnet", "50.00", phone_number=PHONE)

    accepted = await adapter.pay(payment)
    assert accepted.outcome is PaymentOutcome.ACCEPTED  # not confirmed yet: stays SentToBiller
    assert accepted.biller_reference

    headers, body = wait_for_callback()
    result = adapter.parse_callback(headers, body)
    assert result.outcome is PaymentOutcome.CONFIRMED
    assert result.payment_ref == payment.payment_ref
    assert result.biller_reference == accepted.biller_reference

    status = await adapter.query_status(payment.payment_ref)
    assert status.outcome is PaymentOutcome.CONFIRMED


async def test_failed_callback_is_refused(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback
) -> None:
    configure_mock(mock_env.topupnet_url, callback_mode="failed")
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    payment = make_payment("topupnet", "50.00", phone_number=PHONE)

    assert (await adapter.pay(payment)).outcome is PaymentOutcome.ACCEPTED
    result = adapter.parse_callback(*wait_for_callback())

    assert result.outcome is PaymentOutcome.REFUSED
    assert result.payment_ref == payment.payment_ref
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_REFUSED
    assert result.error.raw_code == "OPERATOR_REJECTED"


async def test_hard_case_6_duplicate_callback(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback
) -> None:
    """TopUpNet sends "success" twice. The adapter translates both identically.

    Ignoring the second one is Payment Processing's job (the adapter keeps no state).
    """
    configure_mock(mock_env.topupnet_url, callback_mode="duplicate_success")
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    await adapter.pay(make_payment("topupnet", "50.00", phone_number=PHONE))

    first = adapter.parse_callback(*wait_for_callback())
    second = adapter.parse_callback(*wait_for_callback())
    assert first == second
    assert first.outcome is PaymentOutcome.CONFIRMED


async def test_callback_with_a_wrong_secret_is_rejected(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback
) -> None:
    configure_mock(mock_env.topupnet_url, callback_mode="bad_secret")
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    await adapter.pay(make_payment("topupnet", "50.00", phone_number=PHONE))

    headers, body = wait_for_callback()
    with pytest.raises(CallbackAuthError):
        adapter.parse_callback(headers, body)


async def test_callback_without_the_secret_is_rejected(make_settings, make_payment, wait_for_callback) -> None:
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    await adapter.pay(make_payment("topupnet", "50.00", phone_number=PHONE))

    headers, body = wait_for_callback()
    without_secret = {name: value for name, value in headers.items() if name.lower() != "x-callback-secret"}
    with pytest.raises(CallbackAuthError):
        adapter.parse_callback(without_secret, body)


async def test_callback_with_a_body_that_is_not_json(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback
) -> None:
    configure_mock(mock_env.topupnet_url, callback_mode="malformed")
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    await adapter.pay(make_payment("topupnet", "50.00", phone_number=PHONE))

    headers, body = wait_for_callback()  # the secret is right, the body is not JSON
    with pytest.raises(CallbackPayloadError):
        adapter.parse_callback(headers, body)


async def test_no_callback_ever_arrives_so_status_stays_accepted(
    make_settings, make_payment, configure_mock, mock_env, wait_for_callback
) -> None:
    configure_mock(mock_env.topupnet_url, callback_mode="none")
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    payment = make_payment("topupnet", "50.00", phone_number=PHONE)
    await adapter.pay(payment)

    await asyncio.sleep(0.6)
    assert mock_env.callbacks.empty()
    status = await adapter.query_status(payment.payment_ref)
    assert status.outcome is PaymentOutcome.ACCEPTED  # Payment Processing decides when to give up (A-19)


async def test_sending_the_same_payment_twice_gives_no_second_callback(
    make_settings, make_payment, wait_for_callback, mock_env
) -> None:
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    payment = make_payment("topupnet", "50.00", phone_number=PHONE)

    assert (await adapter.pay(payment)).outcome is PaymentOutcome.ACCEPTED
    wait_for_callback()
    assert (await adapter.pay(payment)).outcome is PaymentOutcome.ACCEPTED  # safe retry
    await asyncio.sleep(0.6)
    assert mock_env.callbacks.empty()


async def test_amount_rejected_by_topupnet_is_refused(make_settings, make_payment) -> None:
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    result = await adapter.pay(make_payment("topupnet", "900.00", phone_number=PHONE))  # above the 500.00 limit
    assert result.outcome is PaymentOutcome.REFUSED
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_INPUT


async def test_query_status_of_a_payment_the_biller_never_saw(make_settings, make_payment) -> None:
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    result = await adapter.query_status(make_payment("topupnet", "50.00", phone_number=PHONE).payment_ref)
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is None


async def test_slow_biller_gives_unknown_on_payment(make_settings, make_payment, configure_mock, mock_env) -> None:
    configure_mock(mock_env.topupnet_url, delay_seconds=2)
    adapter = get_callback_adapter("topupnet", settings=make_settings(timeout=0.5))
    result = await adapter.pay(make_payment("topupnet", "50.00", phone_number=PHONE))
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.TIMEOUT


async def test_biller_that_is_down_on_payment(make_settings, make_payment, configure_mock, mock_env) -> None:
    configure_mock(mock_env.topupnet_url, mode="unavailable")
    adapter = get_callback_adapter("topupnet", settings=make_settings())
    result = await adapter.pay(make_payment("topupnet", "50.00", phone_number=PHONE))
    assert result.outcome is PaymentOutcome.UNKNOWN  # HTTP 503: we cannot be sure it was not processed
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_UNAVAILABLE
