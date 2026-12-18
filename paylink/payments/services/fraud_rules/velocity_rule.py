
from paylink.payments.services.fraud_rules.base_rule import FraudRule


class VelocityRule(FraudRule):
    def __init__(self, block_service):
        super().__init__()
        self.block_service = block_service

    async def validate(self, context):
        if context.recent_payment_count + 1 > context.velocity_limit:
            await self.block_service.block_account(
                user_id=context.customer_id,
                duration_minutes=context.block_duration_minutes,
                reason="Exceeded payment velocity limit.",
            )

            context.is_blocked = True
            context.rejection_reason = (
                "Account blocked because the payment velocity limit "
                "was exceeded."
            )

            return False

        return True
