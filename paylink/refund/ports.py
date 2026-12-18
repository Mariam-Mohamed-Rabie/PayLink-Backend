"""Payment lookup port. Refund module does not import payments module."""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol
from uuid import UUID

from paylink.refund.domain import PaymentSnapshot, PaymentStatus


class PaymentLookupPort(Protocol):
    async def get(self, payment_ref: UUID) -> PaymentSnapshot | None: ...


class AlwaysCompletedPaymentLookup:
    """Test double: every payment_ref maps to a Completed payment."""
    def __init__(self, bill_amount: Decimal = Decimal("100.00"),
                 customer_id: int = 1) -> None:
        self._bill_amount = bill_amount
        self._customer_id = customer_id

    async def get(self, payment_ref: UUID) -> PaymentSnapshot | None:
        return PaymentSnapshot(
            payment_ref=payment_ref,
            status=PaymentStatus.COMPLETED,
            bill_amount=self._bill_amount,
            customer_id=self._customer_id,
        )
