"""ElectroCo MOCK server (development and tests only; never used in production).

Independent of PayLink code on purpose: if the adapter has a bug, the mock must
not share it. It implements the team's ASSUMED ElectroCo contract
(docs/integrations/biller-contracts.md), API v1 and v2.

Run (from the repository root):
    MOCK_ELECTROCO_SIGNING_SECRET=dev-secret uvicorn mock_servers.electroco.main:app --port 8001

Scenarios chosen by METER NUMBER (same for v1 and v2):
    404404  -> METER_NOT_FOUND         500500  -> INTERNAL_ERROR (HTTP 500)
    000000  -> NO_BILL_DUE             999999  -> inquiry works, payment is declined
    other   -> a bill of 350.00 EGP

Behaviour chosen by the CONTROL endpoint  POST /_mock/config :
    {"delay_seconds": 12}                      answer every call 12 s late (timeout tests)
    {"mode": "unavailable" | "malformed" | "normal"}
    POST /_mock/reset                          back to defaults, forget payments
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

app = FastAPI(title="ElectroCo mock", version="mock")

BILL_EGP = "350.00"
BILL_PIASTERS = 35000
_METER = re.compile(r"^[A-Za-z0-9-]{1,32}$")

# Field names per API version.
_NAMES = {
    "v1": {
        "meter": "meter_number", "reference": "reference", "bill_id": "bill_id",
        "tx": "transaction_id", "error": "error_code", "amount_in": "amount", "amount_out": "amount_due",
    },
    "v2": {
        "meter": "meterNo", "reference": "paymentRef", "bill_id": "billId",
        "tx": "transactionId", "error": "errorCode", "amount_in": "amountPiasters", "amount_out": "amountPiasters",
    },
}

_DEFAULT_CONFIG: dict[str, Any] = {"delay_seconds": 0.0, "mode": "normal"}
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


# --- helpers ----------------------------------------------------------------

def _error(version: str, http_status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"status": "error", _NAMES[version]["error"]: code, "message": message}, status_code=http_status
    )


def _signature_problem(version: str, request: Request, raw: bytes) -> JSONResponse | None:
    """v2 only: every request must carry a valid X-Signature."""
    if version != "v2":
        return None
    secret = os.environ.get("MOCK_ELECTROCO_SIGNING_SECRET")
    if not secret:
        return _error(version, 503, "CONFIG_ERROR", "MOCK_ELECTROCO_SIGNING_SECRET is not set on the mock")
    message = f"{request.method.upper()}\n{request.url.path}\n".encode() + raw
    expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    supplied = request.headers.get("X-Signature", "")
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        return _error(version, 401, "INVALID_SIGNATURE", "signature missing or wrong")
    return None


async def _prepare(request: Request, version: str, needs_body: bool) -> tuple[dict[str, Any], Response | None]:
    """Common checks. Returns (parsed body, early response or None)."""
    if version not in _NAMES:
        return {}, JSONResponse({"detail": "unknown API version"}, status_code=404)
    raw = await request.body()  # read first: a slow answer must not race a client that gave up
    if _config["delay_seconds"]:
        await asyncio.sleep(_config["delay_seconds"])
    if _config["mode"] == "unavailable":
        return {}, _error(version, 503, "SERVICE_UNAVAILABLE", "ElectroCo is down")
    if _config["mode"] == "malformed":
        return {}, Response("<html>not json</html>", status_code=200, media_type="text/html")

    if problem := _signature_problem(version, request, raw):
        return {}, problem
    if not needs_body:
        return {}, None
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return {}, _error(version, 400, "INVALID_REQUEST", "body must be a JSON object")
    return body, None


def _amount_piasters(version: str, value: object) -> int | None:
    """v1 sends EGP text, v2 sends whole piasters. None if invalid."""
    if version == "v2":
        return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None
    if not isinstance(value, str):
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
        return None
    return int(amount * 100)


def _meter_problem(version: str, meter: object) -> JSONResponse | None:
    """Scenario meters shared by inquiry and payment."""
    if not isinstance(meter, str) or not _METER.fullmatch(meter):
        return _error(version, 400, "INVALID_REQUEST", "meter is missing or invalid")
    if meter == "404404":
        return _error(version, 404, "METER_NOT_FOUND", "no such meter")
    if meter == "000000":
        return _error(version, 409, "NO_BILL_DUE", "nothing to pay")
    if meter == "500500":
        return _error(version, 500, "INTERNAL_ERROR", "ElectroCo crashed")
    return None


# --- business endpoints -----------------------------------------------------

@app.post("/api/{version}/inquiry")
async def inquiry(version: str, request: Request) -> Response:
    body, early = await _prepare(request, version, needs_body=True)
    if early is not None:
        return early
    names = _NAMES[version]
    meter = body.get(names["meter"])
    if problem := _meter_problem(version, meter):
        return problem
    amount: str | int = BILL_PIASTERS if version == "v2" else BILL_EGP
    return JSONResponse({"status": "ok", names["bill_id"]: f"EC-BILL-{meter}", names["amount_out"]: amount})


@app.post("/api/{version}/payments")
async def pay(version: str, request: Request) -> Response:
    body, early = await _prepare(request, version, needs_body=True)
    if early is not None:
        return early
    names = _NAMES[version]
    reference, meter = body.get(names["reference"]), body.get(names["meter"])
    piasters = _amount_piasters(version, body.get(names["amount_in"]))
    try:
        UUID(str(reference))
    except ValueError:
        return _error(version, 400, "INVALID_REQUEST", "reference must be a UUID")
    if piasters is None:
        return _error(version, 400, "INVALID_REQUEST", "amount is missing or invalid")
    if problem := _meter_problem(version, meter):
        return problem

    # Same reference twice: same answer (safe retry). Different data: refuse.
    previous = _payments.get(reference)
    if previous is not None and (previous["meter"], previous["piasters"]) != (meter, piasters):
        return _error(version, 409, "DUPLICATE_REFERENCE", "reference already used for another payment")
    if previous is None:
        declined = meter == "999999"
        previous = {
            "meter": meter,
            "piasters": piasters,
            "status": "failed" if declined else "paid",
            "tx": f"EC-TX-{len(_payments) + 1:05d}",
        }
        _payments[reference] = previous
    if previous["status"] == "failed":
        return _error(version, 422, "PAYMENT_DECLINED", "ElectroCo declined the payment")
    return JSONResponse({"status": "paid", names["tx"]: previous["tx"]})


@app.get("/api/{version}/payments/{reference}")
async def payment_status(version: str, reference: str, request: Request) -> Response:
    _, early = await _prepare(request, version, needs_body=False)
    if early is not None:
        return early
    names = _NAMES[version]
    record = _payments.get(reference)
    if record is None:
        return JSONResponse({"status": "not_found"}, status_code=404)
    if record["status"] == "failed":
        return JSONResponse({"status": "failed", names["error"]: "PAYMENT_DECLINED"})
    return JSONResponse({"status": "paid", names["tx"]: record["tx"]})
