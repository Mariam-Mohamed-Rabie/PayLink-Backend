from app.modules.payments.models.payment import Payment
from app.modules.payments.services.payment_state_manager import PaymentStatus


class PaymentService:
    def __init__(
        self,
        payment_repository,
        fraud_checker,
        fee_calculator,
        wallet_client,
        biller_client
    ):
        self.payment_repository = payment_repository
        self.fraud_checker = fraud_checker
        self.fee_calculator = fee_calculator
        self.wallet_client = wallet_client
        self.biller_client = biller_client

    def create_payment(self, payment: Payment):
        # Check whether this request was processed before
        existing_payment = self.payment_repository.get_by_idempotency_key(
            payment.customer_id,
            payment.idempotency_key
        )

        if existing_payment:
            return existing_payment

        # New payments must start in Initiated state
        payment.status = PaymentStatus.INITIATED.value

        # Save the new payment
        return self.payment_repository.create(payment)