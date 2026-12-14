"""Pydantic v2 schemas for Refund API."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


StatusLiteral = Literal["pending", "approved", "rejected", "processed"]


class RefundRequestIn(BaseModel):
    """Customer request. No amount field; derived from the payment."""
    payment_ref: UUID
    reason: str


class RefundRejectIn(BaseModel):
    review_note: str | None = None


class RefundOut(BaseModel):
    """Response schema.

    NO bill_amount, NO fee, NO payment_url. Only refund-specific fields.
    'amount' is always the bill amount from the original payment.
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    payment_ref: UUID
    wallet_id: int
    requested_by: int
    amount: Decimal
    reason: str
    status: StatusLiteral
    reviewed_by: int | None
    reviewed_at: datetime | None
    review_note: str | None
    refund_ledger_entry_id: int | None
    created_at: datetime
