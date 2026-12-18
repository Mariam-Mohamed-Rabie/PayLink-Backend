"""TopUpNet adapter: asynchronous REST/JSON with callbacks.

The flow (the key difference from ElectroCo and AquaCo):

    pay()            -> TopUpNet answers "accepted"  -> outcome ACCEPTED
                        (NOT confirmed: the payment stays SentToBiller)
    ...minutes later TopUpNet POSTs PayLink's callback URL with the result
    parse_callback() -> CONFIRMED ("success") or REFUSED ("failed")

This adapter only TRANSLATES. Deciding what a payment's state becomes, and
ignoring a second callback for a payment that is already final, belongs to
Payment Processing (see docs/integrations/person2-questions.md).

The endpoints, field names and callback header are the TEAM'S ASSUMED
CONTRACT (see docs/integrations/biller-contracts.md): the brief only says
"accepted first, then a callback with success or failed".
"""

from __future__ import annotations

import hmac
import json
import logging
import re
from collections.abc import Mapping
from uuid import UUID

import httpx

from paylink.integrations.adapters.base import HttpBillerAdapter
from paylink.integrations.errors import (
    CallbackAuthError,
    CallbackPayloadError,
    IntegrationConfigError,
)
from paylink.integrations.interfaces.biller_adapter import CallbackCapableAdapter
from paylink.integrations.schemas.biller_schemas import (
    BillerError,
    ErrorCode,
    InquiryRequest,
    InquiryResult,
    PaymentOutcome,
    PaymentRequest,
    PaymentResult,
)
from paylink.integrations.utils.currency_converter import format_egp
from paylink.integrations.utils.http import BillerTransportError

logger = logging.getLogger(__name__)

# Egyptian mobile number, 11 digits (010 / 011 / 012 / 015).
_PHONE = re.compile(r"^01[0125]\d{8}$")

_ERROR_MAP: dict[str, ErrorCode] = {
    "INVALID_PHONE": ErrorCode.INVALID_INPUT,
    "INVALID_AMOUNT": ErrorCode.INVALID_INPUT,
    "INVALID_REQUEST": ErrorCode.INVALID_INPUT,
    "DUPLICATE_REFERENCE": ErrorCode.DUPLICATE_REFERENCE,
    "OPERATOR_REJECTED": ErrorCode.BILLER_REFUSED,
    "SERVICE_UNAVAILABLE": ErrorCode.BILLER_UNAVAILABLE,
}


class TopUpNetAdapter(HttpBillerAdapter, CallbackCapableAdapter):
    biller_code = "topupnet"
    display_name = "TopUpNet"

    # Header that carries the shared secret on callbacks (assumed name).
    CALLBACK_SECRET_HEADER = "X-Callback-Secret"

    def __init__(
        self,
        base_url: str,
        timeout: float,
        callback_url: str,
        callback_secret: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(base_url, timeout, client)
        if not callback_url:
            raise IntegrationConfigError("TopUpNet callback URL is not set")
        if not callback_secret:
            raise IntegrationConfigError("TopUpNet callback secret is not set")
        self._callback_url = callback_url
        self._callback_secret = callback_secret.encode("utf-8")

    # --- helpers ---------------------------------------------------------

    @staticmethod
    def _phone(inputs: dict[str, str]) -> str | None:
        phone = inputs.get("phone_number", "").replace(" ", "")
        return phone if _PHONE.fullmatch(phone) else None

    def _biller_error(self, http_status: int, data: dict) -> BillerError:
        raw = data.get("error_code")
        raw_code = str(raw) if raw is not None else None
        if raw_code in _ERROR_MAP:
            code = _ERROR_MAP[raw_code]
        elif http_status >= 500:
            code = ErrorCode.BILLER_UNAVAILABLE
        else:
            code = ErrorCode.BILLER_REFUSED
        return self._error(code, raw_code=raw_code)

    # --- BillerAdapter ---------------------------------------------------

    async def inquire(self, request: InquiryRequest) -> InquiryResult:
        """TopUpNet has no bill to look up (assumption A-10).

        We only check the inputs and echo the amount the customer chose. No
        network call is made.
        """
        if self._phone(request.inputs) is None or request.amount is None:
            return self._failed_inquiry(self._error(ErrorCode.INVALID_INPUT))
        return InquiryResult(biller_code=self.biller_code, amount_due=request.amount)

    async def pay(self, request: PaymentRequest) -> PaymentResult:
        ref = request.payment_ref
        phone = self._phone(request.inputs)
        if phone is None:
            return self._refused(ref, self._error(ErrorCode.INVALID_INPUT))  # nothing was sent
        body = {
            "reference": str(ref),
            "phone_number": phone,
            "amount": format_egp(request.amount),
            "callback_url": self._callback_url,
        }
        try:
            response = await self._send("POST", "/api/topup", json=body)
        except BillerTransportError as exc:
            return self._pay_transport_failure(ref, exc)

        data = self._json_object(response)
        if data is None:
            return self._unknown(ref, self._invalid_response(f"HTTP {response.status_code} without a JSON object"))
        if response.status_code in (200, 202) and data.get("status") == "accepted":
            tn_ref = data.get("topupnet_reference")
            return self._accepted(ref, str(tn_ref) if tn_ref else None)
        if response.status_code < 400:
            # e.g. a synchronous "success": not part of the contract, so we do
            # not trust it. The callback or a status query will settle it.
            return self._unknown(ref, self._invalid_response(f"unexpected status {data.get('status')!r}"))
        return self._pay_failure(ref, self._biller_error(response.status_code, data), response.status_code)

    async def query_status(self, payment_ref: UUID) -> PaymentResult:
        try:
            response = await self._send("GET", f"/api/topup/{payment_ref}")
        except BillerTransportError as exc:
            return self._unknown(payment_ref, self._transport_error(exc))

        data = self._json_object(response)
        if data is None:
            return self._unknown(payment_ref, self._invalid_response(f"HTTP {response.status_code} without JSON"))
        status = data.get("status")
        if status == "accepted":
            tn_ref = data.get("topupnet_reference")
            return self._accepted(payment_ref, str(tn_ref) if tn_ref else None)
        if status == "success":
            tn_ref = data.get("topupnet_reference")
            return self._confirmed(payment_ref, str(tn_ref) if tn_ref else None)
        if status == "failed":
            return self._refused(payment_ref, self._error(ErrorCode.BILLER_REFUSED, data.get("reason_code")))
        if status == "not_found":
            logger.info("topupnet has no record of %s yet", payment_ref)
            return self._unknown(payment_ref)
        return self._unknown(payment_ref, self._biller_error(response.status_code, data))

    # --- CallbackCapableAdapter -----------------------------------------

    def parse_callback(self, headers: Mapping[str, str], body: bytes) -> PaymentResult:
        """Verify a TopUpNet callback and translate it. Does no I/O.

        Raises CallbackAuthError (missing/wrong secret: reply 401) or
        CallbackPayloadError (bad body: reply 400). The secret is checked
        BEFORE the body is read, and compared in constant time.
        """
        lowered = {name.lower(): value for name, value in headers.items()}
        supplied = lowered.get(self.CALLBACK_SECRET_HEADER.lower(), "")
        if not supplied or not hmac.compare_digest(supplied.encode("utf-8"), self._callback_secret):
            raise CallbackAuthError("missing or invalid callback secret")

        try:
            data = json.loads(body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise CallbackPayloadError("callback body is not valid JSON") from exc
        if not isinstance(data, dict):
            raise CallbackPayloadError("callback body must be a JSON object")

        try:
            payment_ref = UUID(str(data.get("reference")))
        except ValueError as exc:
            raise CallbackPayloadError("callback 'reference' is missing or not a UUID") from exc

        tn_ref = data.get("topupnet_reference")
        biller_reference = str(tn_ref) if tn_ref else None
        status = data.get("status")
        if status == "success":
            return PaymentResult(payment_ref, self.biller_code, PaymentOutcome.CONFIRMED, biller_reference)
        if status == "failed":
            reason_code = data.get("reason_code")
            error = self._error(ErrorCode.BILLER_REFUSED, str(reason_code) if reason_code else None)
            return PaymentResult(payment_ref, self.biller_code, PaymentOutcome.REFUSED, biller_reference, error)
        raise CallbackPayloadError(f"callback 'status' must be 'success' or 'failed', got {status!r}")
