
from app.modules.payments.services.fraud_rules.account_block_rule import (
    AccountBlockRule,
)
from app.modules.payments.services.fraud_rules.daily_limit_rule import DailyLimitRule
from app.modules.payments.services.fraud_rules.single_payment_limit_rule import (
    SinglePaymentLimitRule,
)
from app.modules.payments.services.fraud_rules.velocity_rule import VelocityRule


class FraudChecker:

    def __init__(
        self,
        min_amount,
        max_amount,
        block_service
    ):
        self.account_block_rule = AccountBlockRule(block_service)

        self.single_payment_rule = SinglePaymentLimitRule(
            min_amount,
            max_amount
        )

        self.daily_limit_rule = DailyLimitRule()

        self.velocity_rule = VelocityRule(block_service)

        self.account_block_rule.set_next(
            self.single_payment_rule
        ).set_next(
            self.daily_limit_rule
        ).set_next(
            self.velocity_rule
        )

    def check_payment(self, context):
        return self.account_block_rule.check(context)
