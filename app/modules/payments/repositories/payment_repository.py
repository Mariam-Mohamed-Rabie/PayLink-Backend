
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.payments.models.payment import Payment
from app.modules.payments.models.payment_state_history import PaymentStateHistory


class PaymentRepository:

    DAILY_LIMIT_STATUSES = (
        "FundsHeld",
        "SentToBiller",
        "Completed",
        "Unknown",
    )

    def __init__(self, session: Session):
        self.session = session

    def get_by_idempotency_key(
        self,
        customer_id: int,
        idempotency_key: str,
    ):
        statement = select(Payment).where(
            Payment.customer_id == customer_id,
            Payment.idempotency_key == idempotency_key,
        )

        return self.session.execute(statement).scalar_one_or_none()

    def create(self, payment: Payment):
        self.session.add(payment)
        self.session.flush()
        return payment

    def get_by_reference(self, payment_reference: str):
        statement = select(Payment).where(
            Payment.payment_reference == payment_reference
        )

        return self.session.execute(statement).scalar_one_or_none()

    def get_daily_payment_total(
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

        return self.session.execute(statement).scalar_one()

    def get_recent_payment_count(
        self,
        customer_id: int,
        window_start: datetime,
        current_time: datetime,
        exclude_payment_id: int,
    ) -> int:
        statement = select(
            func.count(Payment.payment_id)
        ).where(
            Payment.customer_id == customer_id,
            Payment.payment_id != exclude_payment_id,
            Payment.created_at >= window_start,
            Payment.created_at <= current_time,
        )

        return self.session.execute(statement).scalar_one()

    def add_state_history(
        self,
        payment_id: int,
        from_state: str | None,
        to_state: str,
    ):
        history = PaymentStateHistory(
            payment_id=payment_id,
            from_state=from_state,
            to_state=to_state,
        )

        self.session.add(history)
        self.session.flush()

        return history
