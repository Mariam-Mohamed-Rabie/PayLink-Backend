"""Unit tests for adapters/electroco.py (v1 and v2), with no network.

The biller's answers are written by hand in each test, so a test shows exactly
which reply produces which PayLink result.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from paylink.integrations.adapters.electroco import ElectroCoAdapter
from paylink.integrations.errors import IntegrationConfigError
from paylink.integrations.schemas.biller_schemas import ErrorCode, InquiryRequest, PaymentOutcome
from paylink.integrations.utils.request_signer import HmacSha256Signer

BASE = "http://electroco.test"
SECRET = "unit-test-secret"
INQUIRY = InquiryRequest("electroco", "electricity", {"meter_number": "123456"})


def adapter(client, version: str = "v1", base: str = BASE, timeout: float = 5) -> ElectroCoAdapter:
    signer = HmacSha256Signer(SECRET) if version == "v2" else None
    return ElectroCoAdapter(base, timeout, api_version=version, signer=signer, client=client)


def reply(status: int, body: dict) -> httpx.Response:
    return httpx.Response(status, json=body)


# --- construction ---------------------------------------------------------------------------------

def test_v2_without_a_signer_is_a_configuration_error() -> None:
    with pytest.raises(IntegrationConfigError):
        ElectroCoAdapter(BASE, 5, api_version="v2")


def test_unknown_api_version_is_a_configuration_error() -> None:
    with pytest.raises(IntegrationConfigError):
        ElectroCoAdapter(BASE, 5, api_version="v3")


def test_timeout_must_be_positive() -> None:
    with pytest.raises(ValueError):
        ElectroCoAdapter(BASE, 0)


# --- what goes over the wire ----------------------------------------------------------------------

@pytest.mark.asyncio
async def test_v1_inquiry_wire_format(make_client) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(200, {"status": "ok", "bill_id": "B-1", "amount_due": "350.00"})

    result = await adapter(make_client(handler)).inquire(INQUIRY)

    request = seen[0]
    assert (request.method, request.url.path) == ("POST", "/api/v1/inquiry")
    assert json.loads(request.content) == {"meter_number": "123456"}
    assert "x-signature" not in request.headers  # v1 is unsigned
    assert result.ok
    assert result.amount_due == Decimal("350.00")
    assert result.biller_reference == "B-1"


@pytest.mark.asyncio
async def test_v2_inquiry_is_camel_case_in_piasters_and_signed(make_client) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(200, {"status": "ok", "billId": "B-2", "amountPiasters": 35050})

    result = await adapter(make_client(handler), "v2").inquire(INQUIRY)

    request = seen[0]
    assert request.url.path == "/api/v2/inquiry"
    assert json.loads(request.content) == {"meterNo": "123456"}
    message = b"POST\n/api/v2/inquiry\n" + request.content
    assert request.headers["x-signature"] == hmac.new(SECRET.encode(), message, hashlib.sha256).hexdigest()
    assert result.amount_due == Decimal("350.50")  # converted back to EGP


@pytest.mark.asyncio
async def test_v2_signature_covers_the_base_url_path_prefix(make_client) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(200, {"status": "ok", "amountPiasters": 100})

    await adapter(make_client(handler), "v2", base=f"{BASE}/gateway").inquire(INQUIRY)

    assert seen[0].url.path == "/gateway/api/v2/inquiry"
    message = b"POST\n/gateway/api/v2/inquiry\n" + seen[0].content
    assert seen[0].headers["x-signature"] == hmac.new(SECRET.encode(), message, hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_v1_payment_sends_amount_as_text_and_reference(make_client, make_payment) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(200, {"status": "paid", "transaction_id": "TX-1"})

    payment = make_payment("electroco", "50", meter_number="123456")
    result = await adapter(make_client(handler)).pay(payment)

    assert json.loads(seen[0].content) == {
        "reference": str(payment.payment_ref),
        "meter_number": "123456",
        "amount": "50.00",
    }
    assert result.outcome is PaymentOutcome.CONFIRMED
    assert result.biller_reference == "TX-1"
    assert result.payment_ref == payment.payment_ref


@pytest.mark.asyncio
async def test_v2_payment_sends_whole_piasters_as_a_json_integer(make_client, make_payment) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(200, {"status": "paid", "transactionId": "TX-2"})

    payment = make_payment("electroco", "350.50", meter_number="123456")
    result = await adapter(make_client(handler), "v2").pay(payment)

    body = json.loads(seen[0].content)
    assert body == {"paymentRef": str(payment.payment_ref), "meterNo": "123456", "amountPiasters": 35050}
    assert type(body["amountPiasters"]) is int  # never a float, never text
    assert "x-signature" in seen[0].headers
    assert result.outcome is PaymentOutcome.CONFIRMED


# --- bad input: nothing may be sent ---------------------------------------------------------------

@pytest.mark.parametrize("meter", ["", "   ", "12 34", "a/b", "x" * 33, "<script>"])
@pytest.mark.asyncio
async def test_bad_meter_number_never_reaches_the_biller(make_client, no_network, make_payment, meter) -> None:
    client = adapter(make_client(no_network))
    inquiry = await client.inquire(InquiryRequest("electroco", "electricity", {"meter_number": meter}))
    assert inquiry.error is not None
    assert inquiry.error.code is ErrorCode.INVALID_INPUT

    paid = await client.pay(make_payment("electroco", "50", meter_number=meter))
    assert paid.outcome is PaymentOutcome.REFUSED  # safe: nothing was sent
    assert paid.error is not None
    assert paid.error.code is ErrorCode.INVALID_INPUT


@pytest.mark.asyncio
async def test_missing_meter_field(make_client, no_network) -> None:
    result = await adapter(make_client(no_network)).inquire(InquiryRequest("electroco", "electricity", {}))
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_INPUT


# --- inquiry errors -------------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("http_status", "biller_code", "expected"),
    [
        (404, "METER_NOT_FOUND", ErrorCode.CUSTOMER_NOT_FOUND),
        (409, "NO_BILL_DUE", ErrorCode.NO_PAYABLE_BILL),
        (400, "INVALID_REQUEST", ErrorCode.INVALID_INPUT),
        (401, "INVALID_SIGNATURE", ErrorCode.AUTH_FAILED),
        (500, "INTERNAL_ERROR", ErrorCode.BILLER_UNAVAILABLE),
        (500, "SOMETHING_NEW", ErrorCode.BILLER_UNAVAILABLE),  # unknown code + 5xx
        (422, "SOMETHING_NEW", ErrorCode.BILLER_REFUSED),  # unknown code + 4xx
    ],
)
@pytest.mark.asyncio
async def test_inquiry_error_codes_are_translated(make_client, http_status, biller_code, expected) -> None:
    client = make_client(lambda r: reply(http_status, {"status": "error", "error_code": biller_code}))
    result = await adapter(client).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is expected
    assert result.error.raw_code == biller_code
    assert result.error.biller_code == "electroco"


@pytest.mark.asyncio
async def test_inquiry_failure_has_no_amount(make_client) -> None:
    client = make_client(lambda r: reply(404, {"status": "error", "error_code": "METER_NOT_FOUND"}))
    result = await adapter(client).inquire(INQUIRY)
    assert not result.ok
    assert result.amount_due is None


@pytest.mark.parametrize(
    ("version", "body"),
    [
        ("v1", {"status": "ok", "amount_due": 350.5}),  # a float: precision may be lost
        ("v1", {"status": "ok", "amount_due": "abc"}),
        ("v1", {"status": "ok"}),  # no amount at all
        ("v1", {"status": "ok", "amount_due": "0"}),
        ("v2", {"status": "ok", "amountPiasters": "35050"}),  # text, not a whole number
        ("v2", {"status": "ok", "amountPiasters": 350.5}),
        ("v2", {"status": "ok", "amountPiasters": True}),
    ],
)
@pytest.mark.asyncio
async def test_unusable_amount_in_a_reply_is_invalid_response(make_client, version, body) -> None:
    result = await adapter(make_client(lambda r: reply(200, body)), version).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


@pytest.mark.asyncio
async def test_inquiry_with_a_non_json_reply(make_client) -> None:
    client = make_client(lambda r: httpx.Response(200, text="<html>oops</html>"))
    result = await adapter(client).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


# --- payment outcomes: when is it REFUSED and when UNKNOWN? --------------------------------------

@pytest.mark.parametrize(
    ("http_status", "body", "outcome", "code"),
    [
        # The biller clearly said "no": the money did not move.
        (422, {"error_code": "PAYMENT_DECLINED"}, PaymentOutcome.REFUSED, ErrorCode.BILLER_REFUSED),
        (400, {"error_code": "INVALID_REQUEST"}, PaymentOutcome.REFUSED, ErrorCode.INVALID_INPUT),
        (401, {"error_code": "INVALID_SIGNATURE"}, PaymentOutcome.REFUSED, ErrorCode.AUTH_FAILED),
        (404, {"error_code": "METER_NOT_FOUND"}, PaymentOutcome.REFUSED, ErrorCode.CUSTOMER_NOT_FOUND),
        (409, {"error_code": "NO_BILL_DUE"}, PaymentOutcome.REFUSED, ErrorCode.NO_PAYABLE_BILL),
        # Not sure the payment was skipped: must stay UNKNOWN (money stays held).
        (409, {"error_code": "DUPLICATE_REFERENCE"}, PaymentOutcome.UNKNOWN, ErrorCode.DUPLICATE_REFERENCE),
        (500, {"error_code": "INTERNAL_ERROR"}, PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
        (503, {}, PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
        # A "declined" code on an HTTP 500 is not trustworthy: the server was in trouble.
        (500, {"error_code": "PAYMENT_DECLINED"}, PaymentOutcome.UNKNOWN, ErrorCode.BILLER_REFUSED),
    ],
)
@pytest.mark.asyncio
async def test_payment_error_replies(make_client, make_payment, http_status, body, outcome, code) -> None:
    client = make_client(lambda r: reply(http_status, {"status": "error", **body}))
    result = await adapter(client).pay(make_payment("electroco", "50", meter_number="123456"))
    assert result.outcome is outcome
    assert result.error is not None
    assert result.error.code is code


@pytest.mark.asyncio
async def test_payment_reply_that_is_not_json_is_unknown(make_client, make_payment) -> None:
    client = make_client(lambda r: httpx.Response(200, text="<html>oops</html>"))
    result = await adapter(client).pay(make_payment("electroco", "50", meter_number="123456"))
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


@pytest.mark.asyncio
async def test_payment_reply_with_an_unexpected_status_is_unknown(make_client, make_payment) -> None:
    client = make_client(lambda r: reply(200, {"status": "pending"}))
    result = await adapter(client).pay(make_payment("electroco", "50", meter_number="123456"))
    assert result.outcome is PaymentOutcome.UNKNOWN


# --- network failures while paying (hard case #2) -------------------------------------------------

@pytest.mark.parametrize(
    ("error", "outcome", "code"),
    [
        (httpx.ReadTimeout("slow"), PaymentOutcome.UNKNOWN, ErrorCode.TIMEOUT),
        (httpx.ReadError("reset"), PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
        # Could not even connect: the request never left, so the money cannot have moved.
        (httpx.ConnectError("refused"), PaymentOutcome.REFUSED, ErrorCode.BILLER_UNAVAILABLE),
    ],
)
@pytest.mark.asyncio
async def test_network_failure_while_paying(make_client, make_payment, error, outcome, code) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    result = await adapter(make_client(handler)).pay(make_payment("electroco", "50", meter_number="123456"))
    assert result.outcome is outcome
    assert result.error is not None
    assert result.error.code is code


@pytest.mark.asyncio
async def test_biller_slower_than_the_timeout_gives_unknown_not_refused(make_client, make_payment) -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return reply(200, {"status": "paid"})

    result = await adapter(make_client(slow), timeout=0.2).pay(make_payment("electroco", "50", meter_number="1"))
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.TIMEOUT


@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.ConnectError("refused")])
@pytest.mark.asyncio
async def test_network_failure_on_inquiry_is_just_an_error(make_client, error) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    result = await adapter(make_client(handler)).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code in (ErrorCode.TIMEOUT, ErrorCode.BILLER_UNAVAILABLE)


# --- query_status ---------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_query_status_paid(make_client) -> None:
    ref = uuid4()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(200, {"status": "paid", "transaction_id": "TX-9"})

    result = await adapter(make_client(handler)).query_status(ref)
    assert (seen[0].method, seen[0].url.path) == ("GET", f"/api/v1/payments/{ref}")
    assert result.outcome is PaymentOutcome.CONFIRMED
    assert result.biller_reference == "TX-9"


@pytest.mark.asyncio
async def test_query_status_failed(make_client) -> None:
    client = make_client(lambda r: reply(200, {"status": "failed", "error_code": "PAYMENT_DECLINED"}))
    result = await adapter(client).query_status(uuid4())
    assert result.outcome is PaymentOutcome.REFUSED
    assert result.error is not None
    assert result.error.raw_code == "PAYMENT_DECLINED"


@pytest.mark.asyncio
async def test_query_status_no_record_is_unknown_and_never_failed(make_client) -> None:
    client = make_client(lambda r: reply(404, {"status": "not_found"}))
    result = await adapter(client).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is None


@pytest.mark.asyncio
async def test_query_status_v2_is_signed(make_client) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(200, {"status": "paid", "transactionId": "T"})

    ref = uuid4()
    await adapter(make_client(handler), "v2").query_status(ref)
    message = f"GET\n/api/v2/payments/{ref}\n".encode()
    assert seen[0].headers["x-signature"] == hmac.new(SECRET.encode(), message, hashlib.sha256).hexdigest()


@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.ConnectError("refused")])
@pytest.mark.asyncio
async def test_query_status_network_failure_stays_unknown(make_client, error) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    result = await adapter(make_client(handler)).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN  # even "connection refused": never auto-fail a re-query


@pytest.mark.asyncio
async def test_query_status_garbage_reply_is_unknown(make_client) -> None:
    client = make_client(lambda r: httpx.Response(200, text="nope"))
    result = await adapter(client).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN
