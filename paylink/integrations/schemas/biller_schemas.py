"""Common request/result types shared by every biller adapter.

Each adapter translates its biller's own format (field names, XML, error
codes, piasters, ...) to and from these types. The rest of PayLink only ever
sees these types, so it never depends on one biller's format.

Pure Python, no I/O. All money is Decimal EGP with at most 2 decimal places.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

# --- enums -----------------------------------------------------------------

class ErrorCode(StrEnum):
    """PayLink's own error vocabulary. Adapters map biller codes onto it."""

    INVALID_INPUT = "invalid_input"            # e.g. malformed phone number
    CUSTOMER_NOT_FOUND = "customer_not_found"  # unknown meter / account
    NO_PAYABLE_BILL = "no_payable_bill"        # nothing due, or already paid
    AMOUNT_MISMATCH = "amount_mismatch"        # e.g. AquaCo: above bill amount
    DUPLICATE_REFERENCE = "duplicate_reference"
    BILLER_REFUSED = "biller_refused"          # any other refusal
    BILLER_UNAVAILABLE = "biller_unavailable"  # cannot reach the biller
    TIMEOUT = "timeout"                        # no answer in time
    AUTH_FAILED = "auth_failed"                # biller rejected our signature
    INVALID_RESPONSE = "invalid_response"      # biller answer not understood


class PaymentOutcome(StrEnum):
    """What the biller told us. Payment Processing maps this to its states."""

    CONFIRMED = "confirmed"  # paid          -> Completed
    REFUSED = "refused"      # not paid      -> Failed
    ACCEPTED = "accepted"    # async pending -> stays SentToBiller
    UNKNOWN = "unknown"      # no answer     -> Unknown (never auto-refund)


# --- helpers ---------------------------------------------------------------

def _check_money(amount: object, name: str = "amount") -> None:
    """Amount must be a finite, positive Decimal with at most 2 decimals."""
    if not isinstance(amount, Decimal):
        raise TypeError(f"{name} must be a Decimal, not {type(amount).__name__}")
    if not amount.is_finite() or amount <= 0:
        raise ValueError(f"{name} must be a positive, finite Decimal")
    if amount.as_tuple().exponent < -2:
        raise ValueError(f"{name} must have at most 2 decimal places")


# --- requests --------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class InquiryRequest:
    """Ask a biller what a customer owes.

    ``inputs`` holds the service's required fields by name, exactly as the
    Biller Catalog defines them (e.g. {"meter_number": "123456"}).
    ``amount`` is only used by TopUpNet, which has no bill to look up.
    """

    biller_code: str
    service_code: str
    inputs: dict[str, str] = field(default_factory=dict)
    amount: Decimal | None = None

    def __post_init__(self) -> None:
        if self.amount is not None:
            _check_money(self.amount)


@dataclass(frozen=True, slots=True)
class PaymentRequest:
    """Ask a biller to take a payment.

    ``payment_ref`` is PayLink's unique reference. It is sent to the biller
    so that sending the same payment twice cannot charge twice.
    """

    payment_ref: UUID
    biller_code: str
    service_code: str
    amount: Decimal
    inputs: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _check_money(self.amount)


# --- results ---------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class BillerError:
    """A failure, already translated to PayLink's vocabulary."""

    code: ErrorCode
    message: str                 # clear reason, safe to show to the customer
    biller_code: str
    raw_code: str | None = None  # the biller's own code, kept for logs only


@dataclass(frozen=True, slots=True)
class InquiryResult:
    biller_code: str
    amount_due: Decimal | None = None
    biller_reference: str | None = None
    error: BillerError | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def __post_init__(self) -> None:
        if self.error is None:
            if self.amount_due is None:
                raise ValueError("a successful inquiry needs amount_due")
            _check_money(self.amount_due, "amount_due")
        elif self.amount_due is not None:
            raise ValueError("a failed inquiry must not carry amount_due")


@dataclass(frozen=True, slots=True)
class PaymentResult:
    payment_ref: UUID
    biller_code: str
    outcome: PaymentOutcome
    biller_reference: str | None = None
    error: BillerError | None = None

    def __post_init__(self) -> None:
        if self.outcome is PaymentOutcome.REFUSED and self.error is None:
            raise ValueError("a REFUSED payment needs an error")
