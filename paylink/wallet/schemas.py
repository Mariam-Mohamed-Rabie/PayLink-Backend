"""Pydantic v2 schemas for the Wallet API. Money travels as JSON strings."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BalanceOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "wallet_id": 1,
                "currency": "EGP",
                "available_balance": "600.00",
                "held_balance": "0.00",
            }
        },
    )

    wallet_id: int
    currency: str = Field(description="ISO 4217 code, always EGP for now.")
    available_balance: Decimal = Field(description="Money the customer can spend.")
    held_balance: Decimal = Field(description="Money reserved for unconfirmed payments.")


class LedgerEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bucket: Literal["available", "held"]
    signed_amount: Decimal = Field(description="Positive adds to the bucket, negative removes.")
    entry_type: Literal["topup", "hold", "release", "charge", "refund", "commission"]
    payment_ref: UUID | None = Field(description="Null only for top-ups.")
    created_at: datetime
