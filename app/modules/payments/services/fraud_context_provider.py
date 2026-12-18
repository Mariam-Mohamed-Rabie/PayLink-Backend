
from datetime import datetime, timedelta
from typing import Protocol

from app.core.config import settings
from app.modules.payments.models.payment import Payment
from app.modules.payments.repositories.payment_repository import (
    PaymentRepository,
)
from app.modules.payments.services.block_service import BlockService
from app.modules.payments.services.fraud_context import FraudContext


class FraudContextProvider(Protocol):

    def build_context(self, payment: Payment) -> FraudContext:
        ...


class DatabaseFraudContextProvider:

    def __init__(
        self,
        payment_repository: PaymentRepository,
        block_service: BlockService,
    ):
        self.payment_repository = payment_repository
        self.block_service = block_service

    def build_context(self, payment: Payment) -> FraudContext:
        current_time = datetime.now()

        daily_total = self.payment_repository.get_daily_payment_total(
            customer_id=payment.customer_id,
            current_time=current_time,
            exclude_payment_id=payment.payment_id,
        )

        window_start = current_time - timedelta(
            seconds=settings.VELOCITY_WINDOW_SECONDS
        )

        recent_payment_count = (
            self.payment_repository.get_recent_payment_count(
                customer_id=payment.customer_id,
                window_start=window_start,
                current_time=current_time,
                exclude_payment_id=payment.payment_id,
            )
        )

        is_blocked = self.block_service.is_account_blocked(
            user_id=payment.customer_id
        )

        return FraudContext(
            customer_id=payment.customer_id,
            amount=payment.amount,
            daily_total=daily_total,
            daily_limit=settings.BASIC_DAILY_LIMIT,
            recent_payment_count=recent_payment_count,
            is_blocked=is_blocked,
            velocity_limit=settings.VELOCITY_PAYMENT_LIMIT,
            block_duration_minutes=settings.VELOCITY_BLOCK_MINUTES,
        )
