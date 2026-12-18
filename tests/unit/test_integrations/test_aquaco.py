"""Unit tests for adapters/aquaco.py (SOAP-style XML), with no network."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from paylink.integrations.adapters.aquaco import AquaCoAdapter
from paylink.integrations.schemas.biller_schemas import ErrorCode, InquiryRequest, PaymentOutcome
from paylink.integrations.utils.xml_handler import parse_response

pytestmark = pytest.mark.asyncio

BASE = "http://aquaco.test"
INQUIRY = InquiryRequest("aquaco", "water", {"account_number": "778899"})
ENVELOPE = (
    '<?xml version="1.0"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soap:Body>{body}</soap:Body></soap:Envelope>"
)


def adapter(client, timeout: float = 5) -> AquaCoAdapter:
    return AquaCoAdapter(BASE, timeout, client=client)


def soap(operation: str, result_code: str = "0", **fields: str) -> httpx.Response:
    """A normal AquaCo answer: HTTP 200 with a ResultCode inside."""
    inner = "".join(f"<{name}>{value}</{name}>" for name, value in {"ResultCode": result_code, **fields}.items())
    body = f'<{operation}Response xmlns="urn:aquaco:billing">{inner}</{operation}Response>'
    return httpx.Response(200, content=ENVELOPE.format(body=body), headers={"Content-Type": "text/xml"})


def fault(faultcode: str) -> httpx.Response:
    body = f"<soap:Fault><faultcode>{faultcode}</faultcode><faultstring>problem</faultstring></soap:Fault>"
    return httpx.Response(500, content=ENVELOPE.format(body=body), headers={"Content-Type": "text/xml"})


# --- what goes over the wire ----------------------------------------------------------------------

async def test_inquiry_request_format_and_result(make_client) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return soap("BillInquiry", AmountDue="120.50", BillNo="AQ-1")

    result = await adapter(make_client(handler)).inquire(INQUIRY)

    request = seen[0]
    assert (request.method, request.url.path) == ("POST", "/soap")
    assert request.headers["content-type"].startswith("text/xml")
    assert request.headers["soapaction"] == '"urn:aquaco:billing#BillInquiry"'
    sent = parse_response(request.content)
    assert (sent.name, sent.fields) == ("BillInquiry", {"AccountNo": "778899"})
    assert result.ok
    assert result.amount_due == Decimal("120.50")
    assert result.biller_reference == "AQ-1"


async def test_payment_request_format(make_client, make_payment) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return soap("PayBill", ReceiptNo="R-1")

    payment = make_payment("aquaco", "120.5", account_number="778899")
    result = await adapter(make_client(handler)).pay(payment)

    assert seen[0].headers["soapaction"] == '"urn:aquaco:billing#PayBill"'
    sent = parse_response(seen[0].content)
    assert sent.fields == {"AccountNo": "778899", "TransactionId": str(payment.payment_ref), "Amount": "120.50"}
    assert result.outcome is PaymentOutcome.CONFIRMED
    assert result.biller_reference == "R-1"


@pytest.mark.parametrize("account", ["", "<x>&", "a b", "x" * 33, "1; DROP TABLE", "<![CDATA[x]]>"])
async def test_bad_account_number_never_reaches_the_biller(make_client, no_network, make_payment, account) -> None:
    client = adapter(make_client(no_network))
    inquiry = await client.inquire(InquiryRequest("aquaco", "water", {"account_number": account}))
    assert inquiry.error is not None
    assert inquiry.error.code is ErrorCode.INVALID_INPUT

    paid = await client.pay(make_payment("aquaco", "50", account_number=account))
    assert paid.outcome is PaymentOutcome.REFUSED  # safe: nothing was sent
    assert paid.error is not None
    assert paid.error.code is ErrorCode.INVALID_INPUT


# --- result codes ---------------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("result_code", "expected"),
    [
        ("1001", ErrorCode.CUSTOMER_NOT_FOUND),
        ("1002", ErrorCode.NO_PAYABLE_BILL),
        ("1005", ErrorCode.INVALID_INPUT),
        ("9000", ErrorCode.BILLER_UNAVAILABLE),
        ("7777", ErrorCode.BILLER_REFUSED),  # a code we have never seen
    ],
)
async def test_inquiry_result_codes_are_translated(make_client, result_code, expected) -> None:
    result = await adapter(make_client(lambda r: soap("BillInquiry", result_code))).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is expected
    assert result.error.raw_code == result_code
    assert result.amount_due is None


@pytest.mark.parametrize(
    ("result_code", "outcome", "code"),
    [
        # Hard case #3: paying more than the bill is refused by AquaCo.
        ("1003", PaymentOutcome.REFUSED, ErrorCode.AMOUNT_MISMATCH),
        ("1006", PaymentOutcome.REFUSED, ErrorCode.BILLER_REFUSED),
        ("1001", PaymentOutcome.REFUSED, ErrorCode.CUSTOMER_NOT_FOUND),
        ("1005", PaymentOutcome.REFUSED, ErrorCode.INVALID_INPUT),
        ("7777", PaymentOutcome.REFUSED, ErrorCode.BILLER_REFUSED),
        # We cannot be sure the payment was skipped: UNKNOWN.
        ("1004", PaymentOutcome.UNKNOWN, ErrorCode.DUPLICATE_REFERENCE),
        ("9000", PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
    ],
)
async def test_payment_result_codes(make_client, make_payment, result_code, outcome, code) -> None:
    client = make_client(lambda r: soap("PayBill", result_code))
    result = await adapter(client).pay(make_payment("aquaco", "50", account_number="778899"))
    assert result.outcome is outcome
    assert result.error is not None
    assert result.error.code is code


# --- faults and broken answers --------------------------------------------------------------------

async def test_client_fault_on_payment_is_refused(make_client, make_payment) -> None:
    result = await adapter(make_client(lambda r: fault("soap:Client"))).pay(
        make_payment("aquaco", "50", account_number="778899")
    )
    assert result.outcome is PaymentOutcome.REFUSED
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_INPUT


async def test_server_fault_on_payment_is_unknown(make_client, make_payment) -> None:
    result = await adapter(make_client(lambda r: fault("soap:Server"))).pay(
        make_payment("aquaco", "50", account_number="778899")
    )
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_UNAVAILABLE


async def test_server_fault_on_inquiry_is_just_an_error(make_client) -> None:
    result = await adapter(make_client(lambda r: fault("soap:Server"))).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_UNAVAILABLE


async def test_http_503_with_plain_text_on_payment_is_unknown(make_client, make_payment) -> None:
    client = make_client(lambda r: httpx.Response(503, text="Service Unavailable"))
    result = await adapter(client).pay(make_payment("aquaco", "50", account_number="778899"))
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.BILLER_UNAVAILABLE


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>this is not SOAP</html>"),
        httpx.Response(200, text="not xml"),
        httpx.Response(200, content=b""),
        soap("SomethingElse"),  # the wrong operation came back
    ],
)
async def test_unusable_answer_on_payment_is_unknown(make_client, make_payment, response) -> None:
    result = await adapter(make_client(lambda r: response)).pay(make_payment("aquaco", "50", account_number="778899"))
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


async def test_answer_without_a_result_code_is_invalid(make_client) -> None:
    body = '<BillInquiryResponse xmlns="urn:aquaco:billing"><AmountDue>10.00</AmountDue></BillInquiryResponse>'
    client = make_client(lambda r: httpx.Response(200, content=ENVELOPE.format(body=body)))
    result = await adapter(client).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


@pytest.mark.parametrize("amount", ["", "abc", "-5", "0", "1.234"])
async def test_unusable_amount_in_an_inquiry_reply(make_client, amount) -> None:
    result = await adapter(make_client(lambda r: soap("BillInquiry", AmountDue=amount))).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


async def test_reply_with_an_entity_bomb_is_rejected_not_expanded(make_client) -> None:
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'><soap:Body>"
        "<BillInquiryResponse><ResultCode>&b;</ResultCode></BillInquiryResponse></soap:Body></soap:Envelope>"
    )
    result = await adapter(make_client(lambda r: httpx.Response(200, text=bomb))).inquire(INQUIRY)
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_RESPONSE


# --- network failures while paying ----------------------------------------------------------------

@pytest.mark.parametrize(
    ("error", "outcome", "code"),
    [
        (httpx.ReadTimeout("slow"), PaymentOutcome.UNKNOWN, ErrorCode.TIMEOUT),
        (httpx.ReadError("reset"), PaymentOutcome.UNKNOWN, ErrorCode.BILLER_UNAVAILABLE),
        (httpx.ConnectError("refused"), PaymentOutcome.REFUSED, ErrorCode.BILLER_UNAVAILABLE),
    ],
)
async def test_network_failure_while_paying(make_client, make_payment, error, outcome, code) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    result = await adapter(make_client(handler)).pay(make_payment("aquaco", "50", account_number="778899"))
    assert result.outcome is outcome
    assert result.error is not None
    assert result.error.code is code


async def test_slow_biller_hits_the_timeout(make_client, make_payment) -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return soap("PayBill")

    result = await adapter(make_client(slow), timeout=0.2).pay(make_payment("aquaco", "50", account_number="1"))
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is not None
    assert result.error.code is ErrorCode.TIMEOUT


# --- query_status ---------------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("fields", "outcome"),
    [
        ({"Status": "PAID", "ReceiptNo": "R-7"}, PaymentOutcome.CONFIRMED),
        ({"Status": "FAILED"}, PaymentOutcome.REFUSED),
        ({"Status": "PENDING"}, PaymentOutcome.UNKNOWN),
        ({}, PaymentOutcome.UNKNOWN),
    ],
)
async def test_query_status(make_client, fields, outcome) -> None:
    seen: list[httpx.Request] = []
    ref = uuid4()

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return soap("PaymentStatus", **fields)

    result = await adapter(make_client(handler)).query_status(ref)
    assert parse_response(seen[0].content).fields == {"TransactionId": str(ref)}
    assert result.outcome is outcome
    assert result.payment_ref == ref


async def test_query_status_no_record_is_unknown_and_never_failed(make_client) -> None:
    result = await adapter(make_client(lambda r: soap("PaymentStatus", "1007"))).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN
    assert result.error is None


async def test_query_status_network_failure_stays_unknown(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    result = await adapter(make_client(handler)).query_status(uuid4())
    assert result.outcome is PaymentOutcome.UNKNOWN
