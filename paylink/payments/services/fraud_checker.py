
from decimal import Decimal

from paylink.payments.services.fraud_rules.account_block_rule import (
    AccountBlockRule,
)
from paylink.payments.services.fraud_rules.daily_limit_rule import (
    DailyLimitRule,
)
from paylink.payments.services.fraud_rules.single_payment_limit_rule import (
    SinglePaymentLimitRule,
)
from paylink.payments.services.fraud_rules.velocity_rule import (
    VelocityRule,
)


class FraudChecker:
    def __init__(
        self,
        min_amount: Decimal | None = None,
        max_amount: Decimal | None = None,
        block_service=None,
    ):
        if block_service is None:
            raise ValueError("block_service is required.")

        if (min_amount is None) != (max_amount is None):
            raise ValueError(
                "Both min_amount and max_amount must be provided together."
            )

        self.account_block_rule = AccountBlockRule(block_service)
        self.daily_limit_rule = DailyLimitRule()
        self.velocity_rule = VelocityRule(block_service)

        current_rule = self.account_block_rule

        if min_amount is not None and max_amount is not None:
            self.single_payment_rule = SinglePaymentLimitRule(
                min_amount,
                max_amount,
            )
            current_rule = current_rule.set_next(
                self.single_payment_rule
            )

        current_rule.set_next(
            self.daily_limit_rule
        ).set_next(
            self.velocity_rule
        )

    async def check_payment(self, context):
        return await self.account_block_rule.check(context)
