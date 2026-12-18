
from datetime import datetime, timedelta
from decimal import Decimal

from paylink.payments.clients.biller_client import (
    BillerPaymentRequest,
    BillerPaymentStatus,
)
from paylink.payments.clients.integration_exceptions import (
    IntegrationError,
    IntegrationOutcomeUnknownError,
)
from paylink.payments.models.payment import Payment
from paylink.payments.services.payment_state_manager import (
    PaymentEvent,
    PaymentStateContext,
    PaymentStatus,
)


class PaymentService:

    RETRY_DELAYS_MINUTES = (1, 5, 15)
    MAX_RETRIES = 3

    SERVICE_FEE_STRATEGIES = {
        "electricity": "electricity",
        "water": "water",
        "mobile_topup": "mobile",
    }

    def __init__(
        self,
        payment_repository,
        fraud_checker,
        fee_calculator,
        wallet_client,
        biller_client,
        fraud_context_provider,
        service_repository,
        promotion_repository,
        commission_service=None,
    ):
        self.payment_repository = payment_repository
        self.fraud_checker = fraud_checker
        self.fee_calculator = fee_calculator
        self.wallet_client = wallet_client
        self.biller_client = biller_client
        self.fraud_context_provider = fraud_context_provider
        self.service_repository = service_repository
        self.promotion_repository = promotion_repository
        self.commission_service = commission_service

    def _record_state_transition(
        self,
        payment,
        state_context,
        event,
    ):
        previous_status = state_context.current_state

        state_context.handle_event(event)

        self.payment_repository.add_state_history(
            payment_id=payment.payment_id,
            from_state=previous_status.value,
            to_state=state_context.current_state.value,
        )

    def _create_commission_if_applicable(self, payment):
        if self.commission_service is not None:
            self.commission_service.create_commission(payment)

    def _schedule_first_retry(self, payment, current_time):
        payment.retry_count = 0
        payment.next_retry_at = (
            current_time
            + timedelta(minutes=self.RETRY_DELAYS_MINUTES[0])
        )

    def _schedule_next_retry(self, payment, current_time):
        payment.retry_count += 1

        if payment.retry_count < self.MAX_RETRIES:
            next_delay = self.RETRY_DELAYS_MINUTES[
                payment.retry_count
            ]
            payment.next_retry_at = (
                current_time + timedelta(minutes=next_delay)
            )
        else:
            payment.next_retry_at = None

    def _handle_unknown_biller_outcome(
        self,
        payment,
        state_context,
        current_time,
    ):
        self._record_state_transition(
            payment,
            state_context,
            PaymentEvent.TIMEOUT,
        )

        self._schedule_first_retry(payment, current_time)

    
    def _release_wallet_hold(self, payment, state_context):
        try:
            release_result = self.wallet_client.release_hold(
                customer_id=payment.customer_id,
                payment_reference=payment.payment_reference,
            )

        except IntegrationError:
            # Keep the original biller rejection reason.
            return

        if release_result.success:
            self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.HOLD_RELEASED,
            )


    def create_payment(
        self,
        payment: Payment,
        input_data: dict[str, str] | None = None,
    ):
        existing_payment = self.payment_repository.get_by_idempotency_key(
            payment.customer_id,
            payment.idempotency_key,
        )

        if existing_payment:
            return existing_payment

        service = self.service_repository.get_by_id(
            payment.service_id
        )

        if service is None:
            raise ValueError(
                f"Unknown service ID: {payment.service_id}"
            )

        payment.status = PaymentStatus.INITIATED.value

        service_type = self.SERVICE_FEE_STRATEGIES.get(
            service.code.lower()
        )

        if service_type is None:
            raise ValueError(
                f"No fee strategy mapped for service code: {service.code}"
            )

        active_promotion = self.promotion_repository.get_active_promotion(
            service.biller_id,
            datetime.now(),
        )

        promotion_active = active_promotion is not None

        payment.fee = self.fee_calculator.calculate_fee(
            service_type,
            Decimal(str(payment.amount)),
            promotion_active=promotion_active,
        )

        payment.total_amount = payment.amount + payment.fee

        self.payment_repository.create(payment)

        self.payment_repository.add_state_history(
            payment_id=payment.payment_id,
            from_state=None,
            to_state=PaymentStatus.INITIATED.value,
        )

        state_context = PaymentStateContext(payment)

        fraud_context = self.fraud_context_provider.build_context(payment)

        fraud_passed = self.fraud_checker.check_payment(fraud_context)

        if not fraud_passed:
            payment.failure_reason = fraud_context.rejection_reason

            self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.FRAUD_CHECK_FAILED_OR_INSUFFICIENT_FUNDS,
            )

            return payment

        # Wallet integration:
        # Exceptions are propagated because the current state machine
        # has no valid transition for an uncertain or technical hold failure.
        wallet_result = self.wallet_client.hold_funds(
            customer_id=payment.customer_id,
            amount=payment.total_amount,
            payment_reference=payment.payment_reference,
        )

        if not wallet_result.success:
            payment.failure_reason = (
                wallet_result.failure_reason
                or "Wallet could not hold the required funds."
            )

            self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.FRAUD_CHECK_FAILED_OR_INSUFFICIENT_FUNDS,
            )

            return payment

        self._record_state_transition(
            payment,
            state_context,
            PaymentEvent.FRAUD_CHECKS_PASSED_AND_FUNDS_AVAILABLE,
        )

        self._record_state_transition(
            payment,
            state_context,
            PaymentEvent.REQUEST_SENT_TO_BILLER,
        )

        biller_request = BillerPaymentRequest(
            payment_reference=payment.payment_reference,
            service_id=payment.service_id,
            amount=Decimal(str(payment.amount)),
            input_data=input_data or {},
        )

        try:
            biller_result = self.biller_client.submit_payment(
                biller_request
            )

        except IntegrationOutcomeUnknownError:
            self._handle_unknown_biller_outcome(
                payment,
                state_context,
                datetime.now(),
            )
            return payment

        # IntegrationError is deliberately propagated:
        # there is no valid state transition for a confirmed
        # pre-execution failure in the current state machine.

        if biller_result.status == BillerPaymentStatus.CONFIRMED:
            self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.BILLER_CONFIRMED,
            )

            self._create_commission_if_applicable(payment)

        elif biller_result.status == BillerPaymentStatus.REJECTED:
            payment.failure_reason = (
                biller_result.failure_reason
                or "Biller rejected the payment."
            )

            self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.BILLER_REFUSED,
            )

            self._release_wallet_hold(
                payment,
                state_context,
            )

        elif biller_result.status == BillerPaymentStatus.TIMEOUT:
            self._handle_unknown_biller_outcome(
                payment,
                state_context,
                datetime.now(),
            )

        elif biller_result.status == BillerPaymentStatus.PENDING:
            pass

        else:
            raise ValueError(
                f"Unsupported biller payment status: "
                f"{biller_result.status}"
            )

        return payment

    def check_payment_status(self, payment, current_time=None):
        now = current_time or datetime.now()

        if payment.status != PaymentStatus.UNKNOWN.value:
            return payment

        if payment.next_retry_at is None or payment.next_retry_at > now:
            return payment

        state_context = PaymentStateContext(payment)

        try:
            biller_result = self.biller_client.query_payment(
                payment.payment_reference
            )

        except IntegrationError:
            # The payment remains Unknown.
            # Count this as a retry attempt and schedule the next check.
            self._schedule_next_retry(payment, now)
            return payment

        if biller_result.status == BillerPaymentStatus.CONFIRMED:
            self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.BILLER_CONFIRMED,
            )

            self._create_commission_if_applicable(payment)
            payment.next_retry_at = None

        elif biller_result.status == BillerPaymentStatus.REJECTED:
            payment.failure_reason = (
                biller_result.failure_reason
                or "Biller rejected the payment."
            )

            self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.BILLER_REFUSED,
            )

            self._release_wallet_hold(
                payment,
                state_context,
            )

            payment.next_retry_at = None

        elif biller_result.status in (
            BillerPaymentStatus.PENDING,
            BillerPaymentStatus.TIMEOUT,
        ):
            self._schedule_next_retry(payment, now)

        else:
            raise ValueError(
                f"Unsupported biller payment status: {biller_result.status}"
            )

        return payment
