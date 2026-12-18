"""ElectroCo adapter: REST/JSON, API v1 and the v2 change request.

Everything that differs between v1 and v2 (field names, piasters, signing)
lives in this one file, so the change request touches nothing else:

    v1: snake_case fields, amounts as EGP text ("350.00"), unsigned.
    v2: camelCase fields, amounts as whole piasters (35000), every request
        signed through a RequestSigner.

The endpoints, field names and error codes are the TEAM'S ASSUMED CONTRACT
(see docs/integrations/biller-contracts.md): the brief does not publish them.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from paylink.integrations.adapters.base import HttpBillerAdapter
from paylink.integrations.errors import IntegrationConfigError
from paylink.integrations.schemas.biller_schemas import (
    BillerError,
    ErrorCode,
    InquiryRequest,
    InquiryResult,
    PaymentRequest,
    PaymentResult,
)
from paylink.integrations.utils.currency_converter import (
    egp_to_piasters,
    format_egp,
    parse_egp,
    piasters_to_egp,
)
from paylink.integrations.utils.http import BillerTransportError
from paylink.integrations.utils.request_signer import RequestSigner

logger = logging.getLogger(__name__)

_METER = re.compile(r"^[A-Za-z0-9-]{1,32}$")

# ElectroCo error code -> PayLink error code. Anything else is BILLER_REFUSED
# (or BILLER_UNAVAILABLE for HTTP 5xx).
_ERROR_MAP: dict[str, ErrorCode] = {
    "METER_NOT_FOUND": ErrorCode.CUSTOMER_NOT_FOUND,
    "NO_BILL_DUE": ErrorCode.NO_PAYABLE_BILL,
    "INVALID_REQUEST": ErrorCode.INVALID_INPUT,
    "DUPLICATE_REFERENCE": ErrorCode.DUPLICATE_REFERENCE,
    "INVALID_SIGNATURE": ErrorCode.AUTH_FAILED,
    "PAYMENT_DECLINED": ErrorCode.BILLER_REFUSED,
    "INTERNAL_ERROR": ErrorCode.BILLER_UNAVAILABLE,
}


def _decode_piasters(value: object) -> Decimal:
    """v2 amounts arrive as a whole number of piasters (never a float)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"piasters must be a whole number, got {value!r}")
    return piasters_to_egp(value)


@dataclass(frozen=True, slots=True)
class _Dialect:
    """Field names and amount format of one ElectroCo API version."""

    version: str
    meter: str
    reference: str
    bill_id: str
    transaction_id: str
    error_code: str
    amount_request: str  # field that carries the amount we send
    amount_response: str  # field that carries the amount the biller sends
    encode_amount: Callable[[Decimal], str | int]
    decode_amount: Callable[[object], Decimal]


_V1 = _Dialect(
    version="v1",
    meter="meter_number",
    reference="reference",
    bill_id="bill_id",
    transaction_id="transaction_id",
    error_code="error_code",
    amount_request="amount",
    amount_response="amount_due",
    encode_amount=format_egp,
    decode_amount=parse_egp,
)

_V2 = _Dialect(
    version="v2",
    meter="meterNo",
    reference="paymentRef",
    bill_id="billId",
    transaction_id="transactionId",
    error_code="errorCode",
    amount_request="amountPiasters",
    amount_response="amountPiasters",
    encode_amount=egp_to_piasters,
    decode_amount=_decode_piasters,
)


class ElectroCoAdapter(HttpBillerAdapter):
    biller_code = "electroco"
    display_name = "ElectroCo"

    def __init__(
        self,
        base_url: str,
        timeout: float,
        api_version: str = "v1",
        signer: RequestSigner | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(base_url, timeout, client)
        if api_version == "v1":
            self._dialect, self._signer = _V1, None
        elif api_version == "v2":
            if signer is None:
                raise IntegrationConfigError("ElectroCo API v2 needs a request signer")
            self._dialect, self._signer = _V2, signer
        else:
            raise IntegrationConfigError(f"unsupported ElectroCo API version: {api_version!r}")

    # --- low level -------------------------------------------------------

    async def _call(self, method: str, suffix: str, body: dict[str, Any] | None = None) -> httpx.Response:
        """Send one request, signing it when the API version requires it."""
        path = f"/api/{self._dialect.version}{suffix}"
        raw = b"" if body is None else json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        headers: dict[str, str] = {}
        if raw:
            headers["Content-Type"] = "application/json"
        if self._signer is not None:
            # Sign the path exactly as it appears on the wire.
            wire_path = urlsplit(self._base_url).path + path
            headers[self._signer.header_name] = self._signer.sign(method, wire_path, raw)
        return await self._send(method, path, content=raw or None, headers=headers)

    def _biller_error(self, http_status: int, data: dict[str, Any]) -> BillerError:
        raw = data.get(self._dialect.error_code)
        raw_code = str(raw) if raw is not None else None
        if raw_code in _ERROR_MAP:
            code = _ERROR_MAP[raw_code]
        elif http_status >= 500:
            code = ErrorCode.BILLER_UNAVAILABLE
        else:
            code = ErrorCode.BILLER_REFUSED
        return self._error(code, raw_code=raw_code)

    def _meter(self, inputs: dict[str, str]) -> str | None:
        meter = inputs.get("meter_number", "").strip()
        return meter if _METER.fullmatch(meter) else None

    # --- BillerAdapter ---------------------------------------------------

    async def inquire(self, request: InquiryRequest) -> InquiryResult:
        meter = self._meter(request.inputs)
        if meter is None:
            return self._failed_inquiry(self._error(ErrorCode.INVALID_INPUT))
        try:
            response = await self._call("POST", "/inquiry", {self._dialect.meter: meter})
        except BillerTransportError as exc:
            return self._failed_inquiry(self._transport_error(exc))

        data = self._json_object(response)
        if data is None:
            return self._failed_inquiry(self._invalid_response(f"HTTP {response.status_code} without a JSON object"))
        if response.status_code != 200 or data.get("status") != "ok":
            return self._failed_inquiry(self._biller_error(response.status_code, data))
        try:
            amount = self._dialect.decode_amount(data.get(self._dialect.amount_response))
        except ValueError as exc:
            return self._failed_inquiry(self._invalid_response(str(exc)))
        bill_id = data.get(self._dialect.bill_id)
        return InquiryResult(
            biller_code=self.biller_code,
            amount_due=amount,
            biller_reference=str(bill_id) if bill_id else None,
        )

    async def pay(self, request: PaymentRequest) -> PaymentResult:
        ref = request.payment_ref
        meter = self._meter(request.inputs)
        if meter is None:
            # Nothing was sent, so REFUSED is safe.
            return self._refused(ref, self._error(ErrorCode.INVALID_INPUT))
        body = {
            self._dialect.reference: str(ref),
            self._dialect.meter: meter,
            self._dialect.amount_request: self._dialect.encode_amount(request.amount),
        }
        try:
            response = await self._call("POST", "/payments", body)
        except BillerTransportError as exc:
            return self._pay_transport_failure(ref, exc)

        data = self._json_object(response)
        if data is None:
            return self._unknown(ref, self._invalid_response(f"HTTP {response.status_code} without a JSON object"))
        if response.status_code == 200 and data.get("status") == "paid":
            tx = data.get(self._dialect.transaction_id)
            return self._confirmed(ref, str(tx) if tx else None)
        if response.status_code < 400:
            return self._unknown(ref, self._invalid_response(f"unexpected status {data.get('status')!r}"))
        return self._pay_failure(ref, self._biller_error(response.status_code, data), response.status_code)

    async def query_status(self, payment_ref: UUID) -> PaymentResult:
        try:
            response = await self._call("GET", f"/payments/{payment_ref}")
        except BillerTransportError as exc:
            return self._unknown(payment_ref, self._transport_error(exc))

        data = self._json_object(response)
        if data is None:
            return self._unknown(payment_ref, self._invalid_response(f"HTTP {response.status_code} without JSON"))
        status = data.get("status")
        if status == "paid":
            tx = data.get(self._dialect.transaction_id)
            return self._confirmed(payment_ref, str(tx) if tx else None)
        if status == "failed":
            raw = data.get(self._dialect.error_code)
            return self._refused(
                payment_ref, self._error(ErrorCode.BILLER_REFUSED, raw_code=str(raw) if raw is not None else None)
            )
        if status == "not_found":
            # "No record" is not proof the payment failed (it may still be in
            # flight), so we never turn it into REFUSED.
            logger.info("electroco has no record of %s yet", payment_ref)
            return self._unknown(payment_ref)
        return self._unknown(payment_ref, self._biller_error(response.status_code, data))
