
from decimal import Decimal

from paylink.payments.services.fraud_rules.base_rule import FraudRule


class SinglePaymentLimitRule(FraudRule):
    def __init__(
        self,
        min_amount: Decimal,
        max_amount: Decimal,
    ):
        super().__init__()
        self.min_amount = min_amount
        self.max_amount = max_amount

    async def validate(self, context):
        if context.amount < self.min_amount:
            context.rejection_reason = (
                f"Payment amount is below the minimum allowed "
                f"amount of {self.min_amount} EGP."
            )
            return False

        if context.amount > self.max_amount:
            context.rejection_reason = (
                f"Payment amount exceeds the maximum allowed "
                f"amount of {self.max_amount} EGP."
            )
            return False

        return True
