"""Behaviour shared by every adapter that talks HTTP.

Keeps the three adapters small and, more importantly, keeps the rule that
decides "REFUSED or UNKNOWN?" in ONE place.

The money rule behind it: REFUSED releases the customer's held money, so we
may only say REFUSED when we are SURE the biller did not take the payment.
When in doubt the answer is UNKNOWN (money stays held, Payment Processing
re-queries later). We never guess "failed".
"""

from __future__ import annotations

import logging
from typing import Any, ClassVar
from uuid import UUID

import httpx

from paylink.integrations.interfaces.biller_adapter import BillerAdapter
from paylink.integrations.schemas.biller_schemas import (
    BillerError,
    ErrorCode,
    InquiryResult,
    PaymentOutcome,
    PaymentResult,
)
from paylink.integrations.utils.http import (
    BillerTransportError,
    TransportKind,
    send_request,
)

logger = logging.getLogger(__name__)

# Customer-safe text for every ErrorCode ({biller} = the biller's display name).
_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVALID_INPUT: "Please check the details you entered.",
    ErrorCode.CUSTOMER_NOT_FOUND: "{biller} could not find this account.",
    ErrorCode.NO_PAYABLE_BILL: "There is no bill to pay for this account.",
    ErrorCode.AMOUNT_MISMATCH: "The amount does not match the bill.",
    ErrorCode.DUPLICATE_REFERENCE: "{biller} says this payment was already sent.",
    ErrorCode.BILLER_REFUSED: "{biller} could not process the payment.",
    ErrorCode.BILLER_UNAVAILABLE: "{biller} is not available right now.",
    ErrorCode.TIMEOUT: "{biller} did not answer in time.",
    ErrorCode.AUTH_FAILED: "We could not connect securely to {biller}. Please try again later.",
    ErrorCode.INVALID_RESPONSE: "{biller} sent an answer we could not understand.",
}

# An error with one of these codes does NOT prove the biller skipped the
# payment, so a payment that gets one is UNKNOWN, not REFUSED.
_AMBIGUOUS_CODES = frozenset(
    {
        ErrorCode.TIMEOUT,
        ErrorCode.BILLER_UNAVAILABLE,
        ErrorCode.INVALID_RESPONSE,
        # "I already have this reference": the first attempt may have worked.
        ErrorCode.DUPLICATE_REFERENCE,
    }
)


class HttpBillerAdapter(BillerAdapter):
    """Base class for adapters that call a biller over HTTP."""

    display_name: ClassVar[str]  # used in customer-facing messages

    def __init__(
        self,
        base_url: str,
        timeout: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._client = client

    # --- sending ---------------------------------------------------------

    async def _send(self, method: str, path: str, **kwargs: object) -> httpx.Response:
        return await send_request(
            self._client, method, f"{self._base_url}{path}", timeout=self._timeout, **kwargs
        )

    @staticmethod
    def _json_object(response: httpx.Response) -> dict[str, Any] | None:
        """The reply body as a JSON object, or None if it is anything else."""
        try:
            data = response.json()
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    # --- building errors -------------------------------------------------

    def _error(self, code: ErrorCode, raw_code: str | None = None) -> BillerError:
        return BillerError(
            code=code,
            message=_MESSAGES[code].format(biller=self.display_name),
            biller_code=self.biller_code,
            raw_code=raw_code,
        )

    def _transport_error(self, exc: BillerTransportError) -> BillerError:
        logger.warning("%s transport failure: %s", self.biller_code, exc)
        code = ErrorCode.TIMEOUT if exc.kind is TransportKind.TIMEOUT else ErrorCode.BILLER_UNAVAILABLE
        return self._error(code, raw_code=exc.kind.value)

    def _invalid_response(self, detail: str) -> BillerError:
        logger.warning("%s sent an unusable answer: %s", self.biller_code, detail)
        return self._error(ErrorCode.INVALID_RESPONSE)

    # --- building results ------------------------------------------------

    def _failed_inquiry(self, error: BillerError) -> InquiryResult:
        return InquiryResult(biller_code=self.biller_code, error=error)

    def _confirmed(self, payment_ref: UUID, biller_reference: str | None) -> PaymentResult:
        return PaymentResult(payment_ref, self.biller_code, PaymentOutcome.CONFIRMED, biller_reference)

    def _accepted(self, payment_ref: UUID, biller_reference: str | None) -> PaymentResult:
        return PaymentResult(payment_ref, self.biller_code, PaymentOutcome.ACCEPTED, biller_reference)

    def _refused(self, payment_ref: UUID, error: BillerError) -> PaymentResult:
        return PaymentResult(payment_ref, self.biller_code, PaymentOutcome.REFUSED, error=error)

    def _unknown(self, payment_ref: UUID, error: BillerError | None = None) -> PaymentResult:
        return PaymentResult(payment_ref, self.biller_code, PaymentOutcome.UNKNOWN, error=error)

    def _pay_failure(self, payment_ref: UUID, error: BillerError, http_status: int = 200) -> PaymentResult:
        """The biller answered a payment with an error. REFUSED only if sure."""
        if http_status >= 500 or error.code in _AMBIGUOUS_CODES:
            return self._unknown(payment_ref, error)
        return self._refused(payment_ref, error)

    def _pay_transport_failure(self, payment_ref: UUID, exc: BillerTransportError) -> PaymentResult:
        """Network failure while paying.

        UNREACHABLE means the request never left PayLink, so the biller cannot
        have taken money: REFUSED is safe. TIMEOUT / NETWORK are ambiguous.
        """
        error = self._transport_error(exc)
        if exc.kind is TransportKind.UNREACHABLE:
            return self._refused(payment_ref, error)
        return self._unknown(payment_ref, error)
