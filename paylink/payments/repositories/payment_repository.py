
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.models import CustomerProfileModel
from paylink.payments.models.payment import Payment
from paylink.payments.models.payment_state_history import PaymentStateHistory


class PaymentRepository:
    DAILY_LIMIT_STATUSES = (
        "FundsHeld",
        "SentToBiller",
        "Completed",
        "Unknown",
    )

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_idempotency_key(
        self,
        customer_id: int,
        idempotency_key: str,
    ) -> Payment | None:
        statement = select(Payment).where(
            Payment.customer_id == customer_id,
            Payment.idempotency_key == idempotency_key,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create(self, payment: Payment) -> Payment:
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def get_by_reference(
        self,
        payment_reference: str,
    ) -> Payment | None:
        statement = select(Payment).where(
            Payment.payment_reference == payment_reference
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_daily_payment_total(
        self,
        customer_id: int,
        current_time: datetime,
        exclude_payment_id: int,
    ) -> Decimal:
        day_start = current_time.replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )
        next_day = day_start + timedelta(days=1)

        statement = select(
            func.coalesce(func.sum(Payment.amount), Decimal("0.00"))
        ).where(
            Payment.customer_id == customer_id,
            Payment.payment_id != exclude_payment_id,
            Payment.status.in_(self.DAILY_LIMIT_STATUSES),
            Payment.created_at >= day_start,
            Payment.created_at < next_day,
        )
        result = await self.session.execute(statement)
        return result.scalar_one()

    async def get_recent_payment_count(
        self,
        customer_id: int,
        window_start: datetime,
        current_time: datetime,
        exclude_payment_id: int,
    ) -> int:
        statement = select(func.count(Payment.payment_id)).where(
            Payment.customer_id == customer_id,
            Payment.payment_id != exclude_payment_id,
            Payment.created_at >= window_start,
            Payment.created_at <= current_time,
        )
        result = await self.session.execute(statement)
        return result.scalar_one()

    async def get_customer_verification_level(
        self,
        customer_id: int,
    ) -> str:
        statement = select(
            CustomerProfileModel.verification_level
        ).where(
            CustomerProfileModel.user_id == customer_id
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none() or "basic"

    async def add_state_history(
        self,
        payment_id: int,
        from_state: str | None,
        to_state: str,
    ) -> PaymentStateHistory:
        history = PaymentStateHistory(
            payment_id=payment_id,
            from_state=from_state,
            to_state=to_state,
        )
        self.session.add(history)
        await self.session.flush()
        return history
