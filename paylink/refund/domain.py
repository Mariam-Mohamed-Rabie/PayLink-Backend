"""Refund domain: pure Python, no I/O."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class RefundStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROCESSED = "processed"


class PaymentStatus(StrEnum):
    COMPLETED = "Completed"
    FAILED = "Failed"
    UNKNOWN = "Unknown"
    REJECTED = "Rejected"


class RefundError(Exception):
    """Base class for refund errors."""


class InvalidRefundAmount(RefundError): ...
class InvalidRefundReason(RefundError): ...
class InvalidRefundState(RefundError): ...
class RefundNotFound(RefundError): ...
class RefundAlreadyRequested(RefundError): ...
class PaymentNotRefundable(RefundError): ...
class PaymentNotFound(RefundError): ...
class Forbidden(RefundError): ...
class ForbiddenRole(RefundError): ...


@dataclass(frozen=True, slots=True)
class PaymentSnapshot:
    """Minimal view of a payment from the payments module (via port)."""
    payment_ref: UUID
    status: PaymentStatus
    bill_amount: Decimal
    customer_id: int

    def __post_init__(self) -> None:
        if not isinstance(self.payment_ref, UUID):
            raise InvalidRefundState("payment_ref must be UUID")
        if not isinstance(self.status, PaymentStatus):
            raise InvalidRefundState("status must be PaymentStatus")
        if not isinstance(self.bill_amount, Decimal) or not self.bill_amount.is_finite():
            raise InvalidRefundState("bill_amount must be finite Decimal")
        if self.bill_amount <= 0:
            raise InvalidRefundState("bill_amount must be > 0")
        if not isinstance(self.customer_id, int) or self.customer_id <= 0:
            raise InvalidRefundState("customer_id must be positive int")


@dataclass(frozen=True, slots=True)
class RefundRequest:
    id: int | None
    payment_ref: UUID
    wallet_id: int
    requested_by: int
    amount: Decimal
    reason: str
    status: RefundStatus
    reviewed_by: int | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    refund_ledger_entry_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", RefundStatus(self.status))

        if not isinstance(self.payment_ref, UUID):
            raise InvalidRefundState("payment_ref must be UUID")
        if not isinstance(self.wallet_id, int) or self.wallet_id <= 0:
            raise InvalidRefundState("wallet_id must be positive int")
        if not isinstance(self.requested_by, int) or self.requested_by <= 0:
            raise InvalidRefundState("requested_by must be positive int")

        if not isinstance(self.amount, Decimal) or not self.amount.is_finite():
            raise InvalidRefundAmount("amount must be finite Decimal")
        if self.amount <= 0:
            raise InvalidRefundAmount("amount must be > 0")

        if not isinstance(self.reason, str) or not self.reason.strip():
            raise InvalidRefundReason("reason cannot be empty")

        # State consistency
        if self.status is RefundStatus.PENDING:
            if any(x is not None for x in (
                self.reviewed_by, self.reviewed_at, self.refund_ledger_entry_id
            )):
                raise InvalidRefundState(
                    "pending cannot have reviewer or ledger entry"
                )
        elif self.status in (RefundStatus.APPROVED, RefundStatus.REJECTED):
            if self.reviewed_by is None or self.reviewed_at is None:
                raise InvalidRefundState(
                    f"{self.status.value} requires reviewed_by and reviewed_at"
                )
            if self.refund_ledger_entry_id is not None:
                raise InvalidRefundState(
                    f"{self.status.value} must not have refund_ledger_entry_id"
                )
        elif self.status is RefundStatus.PROCESSED:
            if (self.reviewed_by is None or self.reviewed_at is None
                    or self.refund_ledger_entry_id is None):
                raise InvalidRefundState(
                    "processed requires reviewed_by, reviewed_at, "
                    "and refund_ledger_entry_id"
                )

        if self.reviewed_by is not None and self.reviewed_by == self.requested_by:
            raise InvalidRefundState("reviewer must differ from requester")

        if self.review_note is not None and self.reviewed_by is None:
            raise InvalidRefundState("review_note requires reviewed_by")

    def can_be_reviewed(self) -> bool:
        return self.status is RefundStatus.PENDING

    def is_final(self) -> bool:
        return self.status is RefundStatus.PROCESSED
