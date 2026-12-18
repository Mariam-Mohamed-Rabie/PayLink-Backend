
from datetime import datetime, timedelta, timezone
from typing import Protocol

from paylink.config import get_settings
from paylink.payments.models.payment import Payment
from paylink.payments.repositories.payment_repository import (
    PaymentRepository,
)
from paylink.payments.services.block_service import BlockService
from paylink.payments.services.fraud_context import FraudContext


class FraudContextProvider(Protocol):
    async def build_context(self, payment: Payment) -> FraudContext:
        ...


class DatabaseFraudContextProvider:
    def __init__(
        self,
        payment_repository: PaymentRepository,
        block_service: BlockService,
    ):
        self.payment_repository = payment_repository
        self.block_service = block_service
        self.settings = get_settings()

    async def build_context(self, payment: Payment) -> FraudContext:
        current_time = datetime.now(timezone.utc)

        daily_total = await self.payment_repository.get_daily_payment_total(
            customer_id=payment.customer_id,
            current_time=current_time,
            exclude_payment_id=payment.payment_id,
        )

        verification_level = (
            await self.payment_repository.get_customer_verification_level(
                payment.customer_id
            )
        )

        daily_limit = (
            self.settings.verified_daily_limit
            if verification_level == "verified"
            else self.settings.basic_daily_limit
        )

        window_start = current_time - timedelta(
            seconds=self.settings.velocity_window_seconds
        )

        recent_payment_count = (
            await self.payment_repository.get_recent_payment_count(
                customer_id=payment.customer_id,
                window_start=window_start,
                current_time=current_time,
                exclude_payment_id=payment.payment_id,
            )
        )

        is_blocked = await self.block_service.is_account_blocked(
            user_id=payment.customer_id
        )

        return FraudContext(
            customer_id=payment.customer_id,
            amount=payment.amount,
            daily_total=daily_total,
            daily_limit=daily_limit,
            recent_payment_count=recent_payment_count,
            is_blocked=is_blocked,
            velocity_limit=self.settings.velocity_payment_limit,
            block_duration_minutes=self.settings.velocity_block_minutes,
        )
