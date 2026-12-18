"""AquaCo MOCK server (development and tests only; never used in production).

Independent of PayLink code on purpose. Implements the team's ASSUMED AquaCo
contract (docs/integrations/biller-contracts.md): SOAP-style XML over HTTP,
one endpoint (POST /soap), operation = first element inside <Body>.

Run (from the repository root):
    uvicorn mock_servers.aquaco.main:app --port 8002

Scenarios chosen by ACCOUNT NUMBER:
    404404 -> 1001 account not found      999999 -> payment declined (1006)
    000000 -> 1002 nothing to pay         500500 -> 9000 internal error
    other  -> a bill of 120.50 EGP. Paying MORE than 120.50 -> 1003 (as in the brief)

Behaviour chosen by the CONTROL endpoint  POST /_mock/config :
    {"delay_seconds": 3}                       AquaCo is slow (brief: 2 to 4 seconds)
    {"mode": "unavailable" | "malformed" | "normal"}
    POST /_mock/reset                          back to defaults, forget payments
    Start-up default delay: env MOCK_AQUACO_DELAY_SECONDS (default 0).
"""

from __future__ import annotations

import asyncio
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from uuid import UUID
from xml.etree import ElementTree as ET

from fastapi import FastAPI, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

app = FastAPI(title="AquaCo mock", version="mock")

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
NAMESPACE = "urn:aquaco:billing"
ET.register_namespace("soap", SOAP_NS)

BILL = Decimal("120.50")
_ACCOUNT = re.compile(r"^[A-Za-z0-9-]{1,32}$")

_DEFAULT_CONFIG: dict[str, Any] = {
    "delay_seconds": float(os.environ.get("MOCK_AQUACO_DELAY_SECONDS", "0")),
    "mode": "normal",
}
_config: dict[str, Any] = dict(_DEFAULT_CONFIG)
_payments: dict[str, dict[str, Any]] = {}


class MockConfig(BaseModel):
    delay_seconds: float | None = Field(default=None, ge=0, le=120)
    mode: Literal["normal", "unavailable", "malformed"] | None = None


# --- control endpoints ----------------------------------------------------

@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/_mock/config")
async def set_config(new: MockConfig) -> dict[str, Any]:
    _config.update(new.model_dump(exclude_none=True))
    return _config


@app.post("/_mock/reset")
async def reset() -> dict[str, Any]:
    _config.clear()
    _config.update(_DEFAULT_CONFIG)
    _payments.clear()
    return _config


@app.get("/_mock/state")
async def state() -> dict[str, Any]:
    return {"config": _config, "payments": _payments}


# --- XML helpers ------------------------------------------------------------

def _envelope(first_child: ET.Element) -> bytes:
    envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
    ET.SubElement(envelope, f"{{{SOAP_NS}}}Body").append(first_child)
    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def _reply(operation: str, result_code: str, message: str, **fields: str) -> Response:
    element = ET.Element(f"{operation}Response", {"xmlns": NAMESPACE})
    for name, value in {"ResultCode": result_code, "ResultMessage": message, **fields}.items():
        ET.SubElement(element, name).text = value
    return Response(_envelope(element), media_type="text/xml")


def _fault(faultcode: str, faultstring: str) -> Response:
    fault = ET.Element(f"{{{SOAP_NS}}}Fault")
    ET.SubElement(fault, "faultcode").text = faultcode
    ET.SubElement(fault, "faultstring").text = faultstring
    return Response(_envelope(fault), status_code=500, media_type="text/xml")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


# --- the single SOAP endpoint -----------------------------------------------

@app.post("/soap")
async def soap(request: Request) -> Response:
    raw = await request.body()  # read first: a slow answer must not race a client that gave up
    if _config["delay_seconds"]:
        await asyncio.sleep(_config["delay_seconds"])
    if _config["mode"] == "unavailable":
        return Response("Service Unavailable", status_code=503, media_type="text/plain")
    if _config["mode"] == "malformed":
        return Response("<html>this is not SOAP</html>", media_type="text/html")

    try:
        root = ET.fromstring(raw)
        body = next(child for child in root if _local(child.tag) == "Body")
        operation_element = body[0]
    except (ET.ParseError, StopIteration, IndexError):
        return _fault("soap:Client", "request is not a valid SOAP envelope")

    operation = _local(operation_element.tag)
    expected_action = f'"{NAMESPACE}#{operation}"'
    if request.headers.get("SOAPAction") != expected_action:
        return _fault("soap:Client", f"SOAPAction header must be {expected_action}")
    fields = {_local(child.tag): (child.text or "").strip() for child in operation_element}

    if operation == "BillInquiry":
        return _bill_inquiry(fields)
    if operation == "PayBill":
        return _pay_bill(fields)
    if operation == "PaymentStatus":
        return _payment_status(fields)
    return _fault("soap:Client", f"unknown operation {operation!r}")


def _account_problem(operation: str, account: str) -> Response | None:
    """Scenario accounts shared by inquiry and payment."""
    if not _ACCOUNT.fullmatch(account):
        return _reply(operation, "1005", "AccountNo is missing or invalid")
    if account == "404404":
        return _reply(operation, "1001", "Account not found")
    if account == "000000":
        return _reply(operation, "1002", "No payable bill")
    if account == "500500":
        return _reply(operation, "9000", "AquaCo internal error")
    return None


def _bill_inquiry(fields: dict[str, str]) -> Response:
    account = fields.get("AccountNo", "")
    if problem := _account_problem("BillInquiry", account):
        return problem
    return _reply("BillInquiry", "0", "OK", AmountDue=f"{BILL:.2f}", BillNo=f"AQ-BILL-{account}")


def _pay_bill(fields: dict[str, str]) -> Response:
    account, transaction_id = fields.get("AccountNo", ""), fields.get("TransactionId", "")
    try:
        UUID(transaction_id)
        amount = Decimal(fields.get("Amount", ""))
    except (ValueError, InvalidOperation):
        return _reply("PayBill", "1005", "TransactionId or Amount is invalid")
    if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
        return _reply("PayBill", "1005", "Amount is invalid")

    previous = _payments.get(transaction_id)
    if previous is not None and (previous["account"], previous["amount"]) != (account, amount):
        return _reply("PayBill", "1004", "TransactionId already used for another payment")
    if previous is None:
        if problem := _account_problem("PayBill", account):
            return problem
        if amount > BILL:
            return _reply("PayBill", "1003", "Amount is above the bill amount")
        previous = {
            "account": account,
            "amount": amount,
            "status": "FAILED" if account == "999999" else "PAID",
            "receipt": f"AQ-RCPT-{len(_payments) + 1:05d}",
        }
        _payments[transaction_id] = previous
    if previous["status"] == "FAILED":
        return _reply("PayBill", "1006", "Payment declined")
    return _reply("PayBill", "0", "OK", ReceiptNo=previous["receipt"])


def _payment_status(fields: dict[str, str]) -> Response:
    record = _payments.get(fields.get("TransactionId", ""))
    if record is None:
        return _reply("PaymentStatus", "1007", "Transaction not found")
    return _reply("PaymentStatus", "0", "OK", Status=record["status"], ReceiptNo=record["receipt"])
