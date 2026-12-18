

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class FraudContext:
    customer_id: int
    amount: Decimal

    daily_total: Decimal
    daily_limit: Decimal

    recent_payment_count: int
    is_blocked: bool

    velocity_limit: int = 5
    block_duration_minutes: int = 10

    block_reason: str | None = None
    rejection_reason: str | None = None
