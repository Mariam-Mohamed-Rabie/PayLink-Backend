"""TopUpNet MOCK server (development and tests only; never used in production).

Independent of PayLink code on purpose. Implements the team's ASSUMED TopUpNet
contract (docs/integrations/biller-contracts.md): it answers "accepted" at
once, then POSTs the result to the callback URL it was given.

Run (from the repository root):
    MOCK_TOPUPNET_CALLBACK_SECRET=dev-secret uvicorn mock_servers.topupnet.main:app --port 8003

Behaviour chosen by the CONTROL endpoint  POST /_mock/config :
    {"callback_mode": "success"}               default: one "success" callback
                     "failed"                  one "failed" callback
                     "duplicate_success"       "success" twice  (hard case #6)
                     "success_then_failed"     "success" then a contradicting "failed"
                     "none"                    never call back  (payment stays accepted)
                     "bad_secret"              callback with a WRONG secret
                     "malformed"               callback with a body that is not JSON
    {"callback_delay_seconds": 5}              wait before calling back (default 0.2)
    {"delay_seconds": 12}                      answer /api/topup 12 s late (timeout tests)
    {"mode": "unavailable" | "malformed" | "normal"}
    POST /_mock/callback/{reference}           send a callback NOW: {"plan": "success"}
    POST /_mock/reset                          back to defaults, forget top-ups
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from uuid import UUID

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

app = FastAPI(title="TopUpNet mock", version="mock")

SECRET_HEADER = "X-Callback-Secret"
_PHONE = re.compile(r"^01[0125]\d{8}$")

CallbackPlan = Literal[
    "success", "failed", "duplicate_success", "success_then_failed", "none", "bad_secret", "malformed"
]

# plan -> the callbacks to send, in order
_PLANS: dict[str, list[str]] = {
    "success": ["success"],
    "failed": ["failed"],
    "duplicate_success": ["success", "success"],
    "success_then_failed": ["success", "failed"],
    "none": [],
    "bad_secret": ["success"],
    "malformed": ["success"],
}

_DEFAULT_CONFIG: dict[str, Any] = {
    "delay_seconds": 0.0,
    "mode": "normal",
    "callback_mode": "success",
    "callback_delay_seconds": 0.2,
}
_config: dict[str, Any] = dict(_DEFAULT_CONFIG)
_topups: dict[str, dict[str, Any]] = {}
_background: set[asyncio.Task[None]] = set()  # keeps tasks alive until they finish


class MockConfig(BaseModel):
    delay_seconds: float | None = Field(default=None, ge=0, le=120)
    mode: Literal["normal", "unavailable", "malformed"] | None = None
    callback_mode: CallbackPlan | None = None
    callback_delay_seconds: float | None = Field(default=None, ge=0, le=600)


class CallbackNow(BaseModel):
    plan: CallbackPlan = "success"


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
    for task in list(_background):
        task.cancel()
    _config.clear()
    _config.update(_DEFAULT_CONFIG)
    _topups.clear()
    return _config


@app.get("/_mock/state")
async def state() -> dict[str, Any]:
    return {"config": _config, "topups": _topups}


@app.post("/_mock/callback/{reference}")
async def callback_now(reference: str, body: CallbackNow | None = None) -> Response:
    """Send a callback immediately (deterministic, for tests)."""
    if reference not in _topups:
        return JSONResponse({"status": "not_found"}, status_code=404)
    await _deliver_callbacks(reference, (body or CallbackNow()).plan, delay=0.0)
    return JSONResponse(_topups[reference]["callbacks"])


# --- callbacks -------------------------------------------------------------

async def _deliver_callbacks(reference: str, plan: str, delay: float) -> None:
    await asyncio.sleep(delay)
    record = _topups[reference]
    secret = os.environ.get("MOCK_TOPUPNET_CALLBACK_SECRET", "")
    for status in _PLANS[plan]:
        payload: dict[str, Any] = {
            "reference": reference,
            "topupnet_reference": record["topupnet_reference"],
            "status": status,
        }
        if status == "failed":
            payload.update(reason_code="OPERATOR_REJECTED", reason="The operator rejected the top-up")
        headers = {SECRET_HEADER: "wrong-secret" if plan == "bad_secret" else secret}
        content = b"this is not json" if plan == "malformed" else None
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                if content is not None:
                    response = await client.post(record["callback_url"], content=content, headers=headers)
                else:
                    response = await client.post(record["callback_url"], json=payload, headers=headers)
            outcome: dict[str, Any] = {"sent": status, "http_status": response.status_code}
        except httpx.HTTPError as exc:
            outcome = {"sent": status, "error": type(exc).__name__}
        record["callbacks"].append(outcome)
        # The first well-formed callback decides the final status.
        if plan not in ("bad_secret", "malformed") and record["status"] == "accepted":
            record["status"] = status


# --- business endpoints -----------------------------------------------------

def _error(http_status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"status": "error", "error_code": code, "message": message}, status_code=http_status)


async def _gate() -> Response | None:
    if _config["delay_seconds"]:
        await asyncio.sleep(_config["delay_seconds"])
    if _config["mode"] == "unavailable":
        return _error(503, "SERVICE_UNAVAILABLE", "TopUpNet is down")
    if _config["mode"] == "malformed":
        return Response("<html>not json</html>", media_type="text/html")
    return None


@app.post("/api/topup")
async def create_topup(request: Request) -> Response:
    raw = await request.body()  # read first: a slow answer must not race a client that gave up
    if (early := await _gate()) is not None:
        return early
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return _error(400, "INVALID_REQUEST", "body must be a JSON object")

    reference, phone, callback_url = body.get("reference"), body.get("phone_number"), body.get("callback_url")
    try:
        UUID(str(reference))
    except ValueError:
        return _error(400, "INVALID_REQUEST", "reference must be a UUID")
    if not isinstance(phone, str) or not _PHONE.fullmatch(phone):
        return _error(400, "INVALID_PHONE", "phone number is not a valid mobile number")
    try:
        amount = Decimal(str(body.get("amount")))
    except InvalidOperation:
        return _error(400, "INVALID_AMOUNT", "amount is not a number")
    if not amount.is_finite() or not Decimal("5") <= amount <= Decimal("500") or amount.as_tuple().exponent < -2:
        return _error(400, "INVALID_AMOUNT", "amount must be 5.00 to 500.00 with at most 2 decimals")
    if not isinstance(callback_url, str) or not callback_url.startswith(("http://", "https://")):
        return _error(400, "INVALID_REQUEST", "callback_url must be an http(s) URL")

    # Same reference twice: same answer and NO second callback (safe retry).
    previous = _topups.get(reference)
    if previous is not None:
        if (previous["phone"], previous["amount"]) != (phone, amount):
            return _error(409, "DUPLICATE_REFERENCE", "reference already used for another top-up")
        return JSONResponse(
            {"status": "accepted", "topupnet_reference": previous["topupnet_reference"]}, status_code=202
        )

    _topups[reference] = {
        "phone": phone,
        "amount": amount,
        "callback_url": callback_url,
        "status": "accepted",
        "topupnet_reference": f"TN-{len(_topups) + 1:05d}",
        "callbacks": [],
    }
    plan = _config["callback_mode"]
    if _PLANS[plan]:
        task = asyncio.create_task(_deliver_callbacks(reference, plan, _config["callback_delay_seconds"]))
        _background.add(task)
        task.add_done_callback(_background.discard)
    return JSONResponse(
        {"status": "accepted", "topupnet_reference": _topups[reference]["topupnet_reference"]}, status_code=202
    )


@app.get("/api/topup/{reference}")
async def topup_status(reference: str) -> Response:
    if (early := await _gate()) is not None:
        return early
    record = _topups.get(reference)
    if record is None:
        return JSONResponse({"status": "not_found"}, status_code=404)
    body: dict[str, Any] = {"status": record["status"], "topupnet_reference": record["topupnet_reference"]}
    if record["status"] == "failed":
        body["reason_code"] = "OPERATOR_REJECTED"
    return JSONResponse(body)
