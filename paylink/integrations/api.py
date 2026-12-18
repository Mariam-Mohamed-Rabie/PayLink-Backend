"""HTTP entry points of the Biller Integration module.

Today this is one route: the callback TopUpNet calls when an asynchronous
top-up is finished.

    POST /integrations/topupnet/callback      header: X-Callback-Secret

What this module does: check the secret, translate the body into a
``PaymentResult`` (through the adapter) and hand it over.

What this module does NOT do: change a payment. Payment Processing owns the
payment state, the wallet hold and the SMS. It plugs in once at start-up:

    from paylink.integrations.api import set_payment_result_handler

    async def apply_biller_result(result: PaymentResult) -> None: ...

    set_payment_result_handler(apply_biller_result)

The handler must be safe to call twice with the same result: TopUpNet can
send the same callback more than once (hard case #6) and the adapter keeps no
state. "Ignore the duplicate and log it" belongs in the handler.

Until a handler is registered the route answers 503 and acknowledges nothing,
so a confirmed payment is never "received" and then lost.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from paylink.integrations.errors import (
    CallbackAuthError,
    CallbackPayloadError,
    IntegrationConfigError,
)
from paylink.integrations.registry import get_callback_adapter
from paylink.integrations.schemas.biller_schemas import PaymentResult

logger = logging.getLogger(__name__)

PaymentResultHandler = Callable[[PaymentResult], Awaitable[None]]

# A callback body is a few hundred bytes. Anything bigger is refused before it is read in full.
MAX_CALLBACK_BYTES = 64 * 1024

_handler: PaymentResultHandler | None = None


def set_payment_result_handler(handler: PaymentResultHandler | None) -> None:
    """Register the function that applies a biller result (None removes it, used by tests)."""
    global _handler
    _handler = handler


router = APIRouter(prefix="/integrations", tags=["biller-integration"])


class _BodyTooLarge(Exception):
    pass


async def _read_body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_CALLBACK_BYTES:
        raise _BodyTooLarge
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_CALLBACK_BYTES:
            raise _BodyTooLarge
        chunks.append(chunk)
    return b"".join(chunks)


def _reply(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status_code)


@router.post(
    "/topupnet/callback",
    summary="TopUpNet payment result callback",
    description=(
        "Called by TopUpNet when an asynchronous top-up is finished. "
        "Authenticated with the shared secret in the `X-Callback-Secret` header (no bearer token). "
        "Replies 200 once the result was handed to Payment Processing, 400 for a malformed body, "
        "401 for a missing or wrong secret, 413 for an oversized body, "
        "and 500 or 503 when the result could not be processed (TopUpNet may send it again)."
    ),
    responses={
        200: {"description": "Result accepted", "content": {"application/json": {"example": {"status": "ok"}}}},
        400: {"description": "Malformed body"},
        401: {"description": "Missing or wrong callback secret"},
        413: {"description": "Body too large"},
        500: {"description": "The result handler failed"},
        503: {"description": "Callback not configured, or no result handler registered"},
    },
)
async def topupnet_callback(request: Request) -> JSONResponse:
    try:
        adapter = get_callback_adapter("topupnet")
    except IntegrationConfigError:
        logger.error("topupnet callback received but PAYLINK_TOPUPNET_CALLBACK_SECRET is not configured")
        return _reply(503, "callback is not configured")

    try:
        body = await _read_body(request)
    except _BodyTooLarge:
        return _reply(413, "callback body is too large")

    try:
        result = adapter.parse_callback(request.headers, body)
    except CallbackAuthError:
        logger.warning("topupnet callback rejected: missing or wrong secret")
        return _reply(401, "invalid callback secret")
    except CallbackPayloadError as exc:
        logger.warning("topupnet callback rejected: %s", exc)
        return _reply(400, str(exc))

    if _handler is None:
        logger.error(
            "topupnet callback for payment %s (%s) NOT acknowledged: no result handler is registered",
            result.payment_ref,
            result.outcome.value,
        )
        return _reply(503, "no result handler is registered")

    try:
        await _handler(result)
    except Exception:
        logger.exception("result handler failed for payment %s", result.payment_ref)
        return _reply(500, "could not process the result")

    logger.info("topupnet callback handled: payment %s is %s", result.payment_ref, result.outcome.value)
    return JSONResponse({"status": "ok"})
