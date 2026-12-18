
from decimal import Decimal

from app.modules.payments.services.fraud_context import FraudContext


class MockFraudContextProvider:

    def __init__(self):
        self.daily_total = Decimal("0.00")
        self.daily_limit = Decimal("5000.00")
        self.recent_payment_count = 0
        self.is_blocked = False

    def build_context(self, payment):
        return FraudContext(
            customer_id=payment.customer_id,
            amount=Decimal(str(payment.amount)),
            daily_total=self.daily_total,
            daily_limit=self.daily_limit,
            recent_payment_count=self.recent_payment_count,
            is_blocked=self.is_blocked
        )
