
from decimal import Decimal

from app.modules.payments.models.commission import Commission


class CommissionService:

    COMMISSION_RATE = Decimal("0.40")

    def __init__(self, commission_repository):
        self.commission_repository = commission_repository

    def create_commission(self, payment):
        if payment.agent_id is None:
            return None

        existing_commission = (
            self.commission_repository.get_by_payment_id(
                payment.payment_id
            )
        )

        if existing_commission:
            return existing_commission

        commission_amount = (
            payment.fee * self.COMMISSION_RATE
        )

        commission = Commission(
            payment_id=payment.payment_id,
            agent_id=payment.agent_id,
            commission_rate=self.COMMISSION_RATE,
            commission_amount=commission_amount,
        )

        return self.commission_repository.create(commission)
