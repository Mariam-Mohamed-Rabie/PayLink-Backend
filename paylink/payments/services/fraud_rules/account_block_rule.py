
from paylink.payments.services.fraud_rules.base_rule import FraudRule


class AccountBlockRule(FraudRule):
    def __init__(self, block_service):
        super().__init__()
        self.block_service = block_service

    async def validate(self, context):
        is_blocked = await self.block_service.is_account_blocked(
            context.customer_id
        )

        if is_blocked:
            context.is_blocked = True
            context.rejection_reason = (
                "Payment rejected because the account is currently blocked."
            )
            return False

        return True
