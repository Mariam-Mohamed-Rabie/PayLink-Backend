
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class PaymentRecord(BaseModel):
    payment_ref: UUID
    amount: Decimal = Field(gt=0)
    status: Literal["Completed", "Failed", "Unknown"] = "Completed"


class ReconciliationIn(BaseModel):
    payments: list[PaymentRecord]
    csv_content: str = Field(min_length=1)


class ReconciliationResultOut(BaseModel):
    payment_ref: UUID
    status: str
    expected_amount: Decimal | None
    settlement_amount: Decimal | None
