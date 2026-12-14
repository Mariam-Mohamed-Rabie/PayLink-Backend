"""Pydantic v2 schemas for the Top-up API."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


MethodLiteral = Literal["card", "agent_cash"]
StatusLiteral = Literal["pending", "success", "failed"]


class CardTopupIn(BaseModel):
    card_number: str
    amount: Decimal


class AgentCashTopupIn(BaseModel):
    customer_phone: str
    amount: Decimal


class TopupOut(BaseModel):
    """Response schema. NEVER contains card_number; only card_last4."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    wallet_id: int
    customer_id: int
    method: MethodLiteral
    amount: Decimal
    card_last4: str | None
    agent_id: int | None
    status: StatusLiteral
    failure_reason: str | None
    created_at: datetime
