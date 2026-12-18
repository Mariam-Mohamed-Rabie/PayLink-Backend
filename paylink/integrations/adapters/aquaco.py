"""AquaCo adapter: SOAP-style XML over HTTP.

How AquaCo differs from ElectroCo (and why this is its own adapter):
* one endpoint (POST /soap); the operation is the first element in <Body>
* different field names (AccountNo, TransactionId, Amount, ...)
* errors come as a numeric <ResultCode> inside a normal HTTP 200 answer, or as
  a SOAP <Fault>
* it rejects a payment above the bill amount (code 1003 -> AMOUNT_MISMATCH).
  The adapter does not pre-check this: it does not know the bill, and Payment
  Processing always pays the exact inquired amount (assumption A-10).

The endpoint, element names and result codes are the TEAM'S ASSUMED CONTRACT
(see docs/integrations/biller-contracts.md): the brief does not publish them.
"""

from __future__ import annotations

import re
from uuid import UUID

from paylink.integrations.adapters.base import HttpBillerAdapter
from paylink.integrations.schemas.biller_schemas import (
    BillerError,
    ErrorCode,
    InquiryRequest,
    InquiryResult,
    PaymentRequest,
    PaymentResult,
)
from paylink.integrations.utils.currency_converter import format_egp, parse_egp
from paylink.integrations.utils.http import BillerTransportError
from paylink.integrations.utils.xml_handler import (
    SoapFaultError,
    XmlError,
    build_request,
    parse_response,
)

NAMESPACE = "urn:aquaco:billing"
_ACCOUNT = re.compile(r"^[A-Za-z0-9-]{1,32}$")

# AquaCo <ResultCode> -> PayLink error code. "0" is success.
_RESULT_CODES: dict[str, ErrorCode] = {
    "1001": ErrorCode.CUSTOMER_NOT_FOUND,
    "1002": ErrorCode.NO_PAYABLE_BILL,
    "1003": ErrorCode.AMOUNT_MISMATCH,  # payment above the bill amount
    "1004": ErrorCode.DUPLICATE_REFERENCE,
    "1005": ErrorCode.INVALID_INPUT,
    "1006": ErrorCode.BILLER_REFUSED,  # payment declined
    "1007": ErrorCode.BILLER_REFUSED,  # unknown transaction (status query only)
    "9000": ErrorCode.BILLER_UNAVAILABLE,  # AquaCo internal error
}
_NO_SUCH_TRANSACTION = "1007"


class _Failure(Exception):
    """Internal: AquaCo answered, but not with a success."""

    def __init__(self, error: BillerError, http_status: int) -> None:
        super().__init__(error.code.value)
        self.error = error
        self.http_status = http_status


class AquaCoAdapter(HttpBillerAdapter):
    biller_code = "aquaco"
    display_name = "AquaCo"

    # --- low level -------------------------------------------------------

    async def _soap(self, operation: str, fields: dict[str, str]) -> dict[str, str]:
        """Call one SOAP operation. Returns the reply's fields on success.

        Raises BillerTransportError (network) or _Failure (AquaCo said no).
        """
        response = await self._send(
            "POST",
            "/soap",
            content=build_request(operation, NAMESPACE, fields),
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": f'"{NAMESPACE}#{operation}"',
            },
        )
        status = response.status_code
        try:
            message = parse_response(response.content)
        except SoapFaultError as fault:
            # A "Client" fault means AquaCo rejected our request as malformed.
            if "client" in fault.faultcode.lower():
                raise _Failure(self._error(ErrorCode.INVALID_INPUT, fault.faultcode), 400) from fault
            raise _Failure(self._error(ErrorCode.BILLER_UNAVAILABLE, fault.faultcode or None), 500) from fault
        except XmlError as exc:
            if status >= 500:
                raise _Failure(self._error(ErrorCode.BILLER_UNAVAILABLE, f"http_{status}"), status) from exc
            raise _Failure(self._invalid_response(str(exc)), status) from exc

        if message.name != f"{operation}Response":
            raise _Failure(self._invalid_response(f"unexpected element {message.name!r}"), status)
        result_code = message.fields.get("ResultCode")
        if result_code is None:
            raise _Failure(self._invalid_response("reply has no ResultCode"), status)
        if result_code != "0":
            code = _RESULT_CODES.get(result_code, ErrorCode.BILLER_REFUSED)
            raise _Failure(self._error(code, raw_code=result_code), status)
        return message.fields

    @staticmethod
    def _account(inputs: dict[str, str]) -> str | None:
        account = inputs.get("account_number", "").strip()
        return account if _ACCOUNT.fullmatch(account) else None

    # --- BillerAdapter ---------------------------------------------------

    async def inquire(self, request: InquiryRequest) -> InquiryResult:
        account = self._account(request.inputs)
        if account is None:
            return self._failed_inquiry(self._error(ErrorCode.INVALID_INPUT))
        try:
            fields = await self._soap("BillInquiry", {"AccountNo": account})
        except BillerTransportError as exc:
            return self._failed_inquiry(self._transport_error(exc))
        except _Failure as failure:
            return self._failed_inquiry(failure.error)

        try:
            amount = parse_egp(fields.get("AmountDue"))
        except ValueError as exc:
            return self._failed_inquiry(self._invalid_response(str(exc)))
        return InquiryResult(
            biller_code=self.biller_code,
            amount_due=amount,
            biller_reference=fields.get("BillNo") or None,
        )

    async def pay(self, request: PaymentRequest) -> PaymentResult:
        ref = request.payment_ref
        account = self._account(request.inputs)
        if account is None:
            return self._refused(ref, self._error(ErrorCode.INVALID_INPUT))  # nothing was sent
        try:
            fields = await self._soap(
                "PayBill",
                {"AccountNo": account, "TransactionId": str(ref), "Amount": format_egp(request.amount)},
            )
        except BillerTransportError as exc:
            return self._pay_transport_failure(ref, exc)
        except _Failure as failure:
            return self._pay_failure(ref, failure.error, failure.http_status)
        return self._confirmed(ref, fields.get("ReceiptNo") or None)

    async def query_status(self, payment_ref: UUID) -> PaymentResult:
        try:
            fields = await self._soap("PaymentStatus", {"TransactionId": str(payment_ref)})
        except BillerTransportError as exc:
            return self._unknown(payment_ref, self._transport_error(exc))
        except _Failure as failure:
            if failure.error.raw_code == _NO_SUCH_TRANSACTION:
                # "No record" is not proof the payment failed: stay UNKNOWN.
                return self._unknown(payment_ref)
            return self._unknown(payment_ref, failure.error)

        status = fields.get("Status")
        if status == "PAID":
            return self._confirmed(payment_ref, fields.get("ReceiptNo") or None)
        if status == "FAILED":
            return self._refused(payment_ref, self._error(ErrorCode.BILLER_REFUSED))
        return self._unknown(payment_ref, self._invalid_response(f"unexpected Status {status!r}"))
