
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class PaymentCreate(BaseModel):
    customer_id: int | None = Field(default=None, gt=0)
    agent_id: int | None = Field(default=None, gt=0)
    service_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0)
    idempotency_key: str = Field(min_length=1)
    input_data: dict[str, str] = Field(default_factory=dict)

class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_id: int
    customer_id: int
    agent_id: int | None
    service_id: int
    payment_reference: str
    idempotency_key: str
    amount: Decimal
    fee: Decimal
    total_amount: Decimal
    status: str
    failure_reason: str | None
    retry_count: int
    next_retry_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaymentStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_reference: str
    status: str
    failure_reason: str | None
    retry_count: int
    next_retry_at: datetime | None
    updated_at: datetime
