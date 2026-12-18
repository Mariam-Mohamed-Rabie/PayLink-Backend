
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class NotificationCreate(BaseModel):
    customer_id: int = Field(gt=0)
    payment_ref: UUID | None = None
    channel: Literal["email", "sms", "push"]
    recipient: str = Field(min_length=1)
    message: str = Field(min_length=1)


class NotificationResponse(BaseModel):
    id: int
    channel: str
    recipient: str
    status: str
    attempts: int
