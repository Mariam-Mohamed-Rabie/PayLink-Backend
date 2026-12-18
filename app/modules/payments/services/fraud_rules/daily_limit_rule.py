

from app.modules.payments.services.fraud_rules.base_rule import FraudRule


class DailyLimitRule(FraudRule):

    def validate(self, context):

        projected_daily_total = context.daily_total + context.amount

        if projected_daily_total > context.daily_limit:
            context.rejection_reason = (
                f"Daily payment limit exceeded. "
                f"Allowed limit: {context.daily_limit} EGP."
            )
            return False

        return True
