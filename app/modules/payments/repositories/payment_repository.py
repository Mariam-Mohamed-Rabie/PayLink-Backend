from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.payments.models.payment import Payment


class PaymentRepository:

    def __init__(self, session: Session):
        self.session = session

    def get_by_idempotency_key(
        self,
        customer_id: int,
        idempotency_key: str
    ):
        statement = select(Payment).where(
            Payment.customer_id == customer_id,
            Payment.idempotency_key == idempotency_key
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