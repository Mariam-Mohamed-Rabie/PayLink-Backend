"""Unit tests for adapters/topupnet.py: asynchronous payments and callbacks."""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from paylink.integrations.adapters.topupnet import TopUpNetAdapter
from paylink.integrations.errors import (
    CallbackAuthError,
    CallbackPayloadError,
    IntegrationConfigError,
)
from paylink.integrations.interfaces.biller_adapter import CallbackCapableAdapter
from paylink.integrations.schemas.biller_schemas import ErrorCode, InquiryRequest, PaymentOutcome

BASE = "http://topupnet.test"
CALLBACK_URL = "http://paylink.test/integrations/topupnet/callback"
SECRET = "unit-test-callback-secret"
PHONE = "01012345678"


def adapter(client=None, timeout: float = 5) -> TopUpNetAdapter:
    return TopUpNetAdapter(BASE, timeout, CALLBACK_URL, SECRET, client=client)


def callback_body(status: str, ref=None, **extra: str) -> bytes:
    return json.dumps({"reference": str(ref or uuid4()), "status": status, **extra}).encode()


GOOD_HEADERS = {"X-Callback-Secret": SECRET}


# --- construction ---------------------------------------------------------------------------------

@pytest.mark.parametrize(("url", "secret"), [("", SECRET), (CALLBACK_URL, "")])
def test_callback_url_and_secret_are_required(url: str, secret: str) -> None:
    with pytest.raises(IntegrationConfigError):
        TopUpNetAdapter(BASE, 5, url, secret)


def test_it_is_a_callback_capable_adapter() -> None:
    assert isinstance(adapter(), CallbackCapableAdapter)


# --- inquiry: TopUpNet has no bill, so no network call --------------------------------------------

@pytest.mark.asyncio
async def test_inquiry_only_validates_and_echoes_the_amount(make_client, no_network) -> None:
    result = await adapter(make_client(no_network)).inquire(
        InquiryRequest("topupnet", "mobile_topup", {"phone_number": PHONE}, Decimal("50.00"))
    )
    assert result.ok
    assert result.amount_due == Decimal("50.00")


@pytest.mark.parametrize("phone", ["", "123", "01312345678", "0101234567", "010123456789", "abc", "+201012345678"])
@pytest.mark.asyncio
async def test_inquiry_with_a_bad_phone_number(make_client, no_network, phone) -> None:
    result = await adapter(make_client(no_network)).inquire(
        InquiryRequest("topupnet", "mobile_topup", {"phone_number": phone}, Decimal("50"))
    )
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_INPUT


@pytest.mark.asyncio
async def test_inquiry_without_an_amount_is_invalid(make_client, no_network) -> None:
    result = await adapter(make_client(no_network)).inquire(
        InquiryRequest("topupnet", "mobile_topup", {"phone_number": PHONE})
    )
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_INPUT


@pytest.mark.asyncio
async def test_phone_number_with_spaces_is_accepted(make_client, no_network) -> None:
    result = await adapter(make_client(no_network)).inquire(
        InquiryRequest("topupnet", "mobile_topup", {"phone_number": "010 1234 5678"}, Decimal("10"))
    )
    assert result.ok


# --- pay: the answer is ACCEPTED, never CONFIRMED -------------------------------------------------

@pytest.mark.asyncio
async def test_pay_sends_the_right_body_and_returns_accepted(make_client, make_payment) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(202, json={"status": "accepted", "topupnet_reference": "TN-1"})

    payment = make_payment("topupnet", "50", phone_number=PHONE)
    result = await adapter(make_client(handler)).pay(payment)

    assert (seen[0].method, seen[0].url.path) == ("POST", "/api/topup")
    assert json.loads(seen[0].content) == {
        "reference": str(payment.payment_ref),
        "phone_number": PHONE,
        "amount": "50.00",
        "callback_url": CALLBACK_URL,
    }
    assert result.outcome is PaymentOutcome.ACCEPTED
    assert result.biller_reference == "TN-1"


@pytest.mark.asyncio
async def test_http_200_accepted_is_also_accepted(make_client, make_payment) -> None:
    client = make_client(lambda r: httpx.Response(200, json={"status": "accepted"}))
    result = await adapter(client).pay(make_payment("topupnet", "50", phone_number=PHONE))
    assert result.outcome is PaymentOutcome.ACCEPTED


@pytest.mark.asyncio
async def test_a_synchronous_success_is_not_trusted(make_client, make_payment) -> None:
    """Not part of the contract: only a callback or a status query may confirm."""
    client = make_client(lambda r: httpx.Response(200, json={"status": "success"}))
    result = await adapter(client).pay(make_payment("topupnet", "50", phone_number=PHONE))
    assert result.outcome is PaymentOutcome.UNKNOWN


@pytest.mark.asyncio
async def test_bad_phone_is_refused_without_calling_the_biller(make_client, no_network, make_payment) -> None:
    result = await adapter(make_client(no_network)).pay(make_payment("topupnet", "50", phone_number="123"))
    assert result.outcome is PaymentOutcome.REFUSED
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_INPUT


@pytest.mark.parametrize(
    ("http_status", "error_code", "outcome", "code"),
    [
        (400, "INVALID_PHONE", PaymentOutcome.REFUSED, ErrorCode.INVALID_INPUT),
        (400, "INVALID_AMOUNT", PaymentOutcome.REFUSED, ErrorCode.INVALID_INPUT),
        (422, "OPERATOR_REJECTED", PaymentOutcome.REFUSED, ErrorCode.BILLER_REFUSED),
        (409, "DUPLICATE_REFERENCE", PaymentOutcome.UNKNOWN, ErrorCode.DUPLICATE_REFERENCE),
        (503, "SERVICE_UNAVAILABLE", PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
        (500, "WHO_KNOWS", PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
    ],
)
@pytest.mark.asyncio
async def test_pay_error_replies(make_client, make_payment, http_status, error_code, outcome, code) -> None:
    client = make_client(lambda r: httpx.Response(http_status, json={"status": "error", "error_code": error_code}))
    result = await adapter(client).pay(make_payment("topupnet", "50", phone_number=PHONE))
    assert result.outcome is outcome
    assert result.error is not None
    assert result.error.code is code


@pytest.mark.asyncio
async def test_pay_reply_that_is_not_json_is_unknown(make_client, make_payment) -> None:
    client = make_client(lambda r: httpx.Response(200, text="<html/>"))
    result = await adapter(client).pay(make_payment("topupnet", "50", phone_number=PHONE))
    assert result.outcome is PaymentOutcome.UNKNOWN


@pytest.mark.parametrize(
    ("error", "outcome", "code"),
    [
        (httpx.ReadTimeout("slow"), PaymentOutcome.UNKNOWN, ErrorCode.TIMEOUT),
        (httpx.ReadError("reset"), PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
        (httpx.ConnectError("refused"), PaymentOutcome.REFUSED, ErrorCode.BILLER_UNAVAILABLE),
    ],
)
@pytest.mark.asyncio
async def test_network_failure_while_paying(make_client, make_payment, error, outcome, code) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    result = await adapter(make_client(handler)).pay(make_payment("topupnet", "50", phone_number=PHONE))
    assert result.outcome is outcome
    assert result.error is not None
    assert result.error.code is code


@pytest.mark.asyncio
async def test_slow_biller_hits_the_timeout(make_client, make_payment) -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(202, json={"status": "accepted"})

    result = await adapter(make_client(slow), timeout=0.2).pay(make_payment("topupnet", "50", phone_number=PHONE))
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.TIMEOUT


# --- query_status ---------------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("http_status", "body", "outcome"),
    [
        (200, {"status": "accepted", "topupnet_reference": "TN-1"}, PaymentOutcome.ACCEPTED),
        (200, {"status": "success", "topupnet_reference": "TN-1"}, PaymentOutcome.CONFIRMED),
        (200, {"status": "failed", "reason_code": "OPERATOR_REJECTED"}, PaymentOutcome.REFUSED),
        (404, {"status": "not_found"}, PaymentOutcome.UNKNOWN),
        (200, {"status": "weird"}, PaymentOutcome.UNKNOWN),
    ],
)
@pytest.mark.asyncio
async def test_query_status(make_client, http_status, body, outcome) -> None:
    ref = uuid4()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(http_status, json=body)

    result = await adapter(make_client(handler)).query_status(ref)
    assert (seen[0].method, seen[0].url.path) == ("GET", f"/api/topup/{ref}")
    assert result.outcome is outcome


@pytest.mark.asyncio
async def test_query_status_no_record_has_no_error(make_client) -> None:
    client = make_client(lambda r: httpx.Response(404, json={"status": "not_found"}))
    result = await adapter(client).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is None


@pytest.mark.asyncio
async def test_query_status_network_failure_stays_unknown(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    result = await adapter(make_client(handler)).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN


# --- parse_callback (synchronous, no I/O) ---------------------------------------------------------

def test_success_callback_is_confirmed() -> None:
    ref = uuid4()
    body = callback_body("success", ref, topupnet_reference="TN-5")
    result = adapter().parse_callback(GOOD_HEADERS, body)
    assert result.outcome is PaymentOutcome.CONFIRMED
    assert result.payment_ref == ref
    assert result.biller_reference == "TN-5"
    assert result.error is None


def test_failed_callback_is_refused_with_the_reason() -> None:
    ref = uuid4()
    result = adapter().parse_callback(GOOD_HEADERS, callback_body("failed", ref, reason_code="OPERATOR_REJECTED"))
    assert result.outcome is PaymentOutcome.REFUSED
    assert result.payment_ref == ref
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_REFUSED
    assert result.error.raw_code == "OPERATOR_REJECTED"


@pytest.mark.parametrize("name", ["X-Callback-Secret", "x-callback-secret", "X-CALLBACK-SECRET"])
def test_header_name_is_case_insensitive(name: str) -> None:
    result = adapter().parse_callback({name: SECRET}, callback_body("success"))
    assert result.outcome is PaymentOutcome.CONFIRMED


def test_duplicate_callback_translates_the_same_way_both_times() -> None:
    """Hard case #6: the adapter is stateless. Ignoring the 2nd one is Payment Processing's job."""
    body = callback_body("success", uuid4())
    first = adapter().parse_callback(GOOD_HEADERS, body)
    second = adapter().parse_callback(GOOD_HEADERS, body)
    assert first == second


@pytest.mark.parametrize("headers", [{}, {"X-Callback-Secret": ""}, {"X-Callback-Secret": "wrong"}, {"Other": SECRET}])
def test_missing_or_wrong_secret_is_rejected(headers: dict[str, str]) -> None:
    with pytest.raises(CallbackAuthError):
        adapter().parse_callback(headers, callback_body("success"))


def test_the_secret_is_checked_before_the_body_is_read() -> None:
    """A caller without the secret must get the auth error, not a hint about the payload."""
    with pytest.raises(CallbackAuthError):
        adapter().parse_callback({"X-Callback-Secret": "wrong"}, b"this is not json")


@pytest.mark.parametrize(
    "body",
    [
        b"this is not json",
        b"",
        b"\xff\xfe",
        b"[1, 2, 3]",  # JSON, but not an object
        b'"text"',
        json.dumps({"status": "success"}).encode(),  # no reference
        json.dumps({"reference": "not-a-uuid", "status": "success"}).encode(),
        json.dumps({"reference": str(uuid4())}).encode(),  # no status
        json.dumps({"reference": str(uuid4()), "status": "pending"}).encode(),
        json.dumps({"reference": str(uuid4()), "status": "SUCCESS"}).encode(),  # wrong case
    ],
)
def test_bad_body_is_a_payload_error(body: bytes) -> None:
    with pytest.raises(CallbackPayloadError):
        adapter().parse_callback(GOOD_HEADERS, body)
