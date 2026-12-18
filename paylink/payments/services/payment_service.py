
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from paylink.biller.domain import validate_amount
from paylink.integrations.registry import get_adapter
from paylink.integrations.schemas.biller_schemas import (
    PaymentOutcome,
    PaymentRequest,
)
from paylink.payments.services.payment_state_manager import (
    PaymentEvent,
    PaymentStateContext,
    PaymentStatus,
)
from paylink.wallet.domain import DuplicateOperation, WalletError
from paylink.wallet.repository import WalletNotFound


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
        wallet_service,
        fraud_context_provider,
        biller_catalog_repository,
        promotion_repository,
        commission_service=None,
        adapter_factory=get_adapter,
    ):
        self.payment_repository = payment_repository
        self.fraud_checker = fraud_checker
        self.fee_calculator = fee_calculator
        self.wallet_service = wallet_service
        self.fraud_context_provider = fraud_context_provider
        self.biller_catalog_repository = biller_catalog_repository
        self.promotion_repository = promotion_repository
        self.commission_service = commission_service
        self.adapter_factory = adapter_factory

    @staticmethod
    def _payment_uuid(payment):
        return UUID(str(payment.payment_reference))

    async def _record_state_transition(
        self,
        payment,
        state_context,
        event,
    ):
        previous_status = state_context.current_state

        state_context.handle_event(event)

        await self.payment_repository.add_state_history(
            payment_id=payment.payment_id,
            from_state=previous_status.value,
            to_state=state_context.current_state.value,
        )

    async def _create_commission_if_applicable(self, payment):
        if self.commission_service is None or payment.agent_id is None:
            return

        commission = await self.commission_service.create_commission(payment)

        if commission is None or commission.commission_amount <= 0:
            return

        try:
            wallet_id = await self.wallet_service.get_wallet_id(
                payment.agent_id
            )

            await self.wallet_service.credit_commission(
                wallet_id=wallet_id,
                amount=commission.commission_amount,
                payment_ref=self._payment_uuid(payment),
            )

        except DuplicateOperation:
            # Commission was already credited for this payment.
            return

        except (WalletError, WalletNotFound):
            # Commission credit can be retried separately.
            # Do not undo an already completed payment.
            return

    def _schedule_first_retry(self, payment, current_time):
        payment.retry_count = 0
        payment.next_retry_at = (
            current_time
            + timedelta(minutes=self.RETRY_DELAYS_MINUTES[0])
        )

    def _schedule_next_retry(self, payment, current_time):
        payment.retry_count += 1

        if payment.retry_count < self.MAX_RETRIES:
            delay = self.RETRY_DELAYS_MINUTES[payment.retry_count]
            payment.next_retry_at = current_time + timedelta(minutes=delay)
        else:
            payment.next_retry_at = None

    async def _mark_unknown(
        self,
        payment,
        state_context,
        current_time,
    ):
        if state_context.current_state != PaymentStatus.UNKNOWN:
            await self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.TIMEOUT,
            )

        self._schedule_first_retry(payment, current_time)

    async def _release_wallet_hold(self, payment, state_context):
        try:
            wallet_id = await self.wallet_service.get_wallet_id(
                payment.customer_id
            )

            await self.wallet_service.release(
                wallet_id=wallet_id,
                amount=Decimal(str(payment.total_amount)),
                payment_ref=self._payment_uuid(payment),
            )

        except (WalletError, WalletNotFound):
            # Keep the payment Failed if the hold could not be released.
            return False

        if state_context.current_state == PaymentStatus.FAILED:
            await self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.HOLD_RELEASED,
            )

        return True

    async def _complete_confirmed_payment(
        self,
        payment,
        state_context,
        current_time,
    ):
        try:
            wallet_id = await self.wallet_service.get_wallet_id(
                payment.customer_id
            )

            await self.wallet_service.charge(
                wallet_id=wallet_id,
                amount=Decimal(str(payment.total_amount)),
                payment_ref=self._payment_uuid(payment),
            )

        except (WalletError, WalletNotFound):
            # The biller may already have completed the payment.
            # Keep the funds held and reconcile instead of refunding.
            await self._mark_unknown(
                payment,
                state_context,
                current_time,
            )
            payment.failure_reason = (
                "Biller confirmed payment, but wallet settlement "
                "could not be completed. Reconciliation is required."
            )
            return False

        await self._record_state_transition(
            payment,
            state_context,
            PaymentEvent.BILLER_CONFIRMED,
        )

        payment.failure_reason = None
        payment.next_retry_at = None

        await self._create_commission_if_applicable(payment)
        return True

    async def _validate_input_data(self, service, input_data):
        input_data = input_data or {}

        missing_fields = [
            field.name
            for field in service.required_fields()
            if not input_data.get(field.name)
        ]

        if missing_fields:
            raise ValueError(
                "Missing required service fields: "
                + ", ".join(missing_fields)
            )

        return input_data

    async def create_payment(
        self,
        payment,
        input_data: dict[str, str] | None = None,
    ):
        existing_payment = (
            await self.payment_repository.get_by_idempotency_key(
                payment.customer_id,
                payment.idempotency_key,
            )
        )

        if existing_payment is not None:
            return existing_payment

        biller, service = (
            await self.biller_catalog_repository.get_biller_for_service(
                payment.service_id
            )
        )

        if biller is None or service is None:
            raise ValueError(
                f"Unknown service ID: {payment.service_id}"
            )

        amount = Decimal(str(payment.amount))
        validate_amount(service, biller, amount)

        input_data = await self._validate_input_data(
            service,
            input_data,
        )

        payment.status = PaymentStatus.INITIATED.value

        service_type = self.SERVICE_FEE_STRATEGIES.get(
            service.code.lower()
        )

        if service_type is None:
            raise ValueError(
                f"No fee strategy mapped for service code: {service.code}"
            )

        current_time = datetime.now(timezone.utc)

        active_promotion = (
            await self.promotion_repository.get_active_promotion(
                biller.id,
                current_time,
            )
        )

        payment.fee = self.fee_calculator.calculate_fee(
            service_type,
            amount,
            promotion_active=active_promotion is not None,
        )

        payment.total_amount = amount + payment.fee

        await self.payment_repository.create(payment)

        await self.payment_repository.add_state_history(
            payment_id=payment.payment_id,
            from_state=None,
            to_state=PaymentStatus.INITIATED.value,
        )

        state_context = PaymentStateContext(payment)

        fraud_context = await self.fraud_context_provider.build_context(
            payment
        )

        fraud_passed = await self.fraud_checker.check_payment(
            fraud_context
        )

        if not fraud_passed:
            payment.failure_reason = fraud_context.rejection_reason

            await self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.FRAUD_CHECK_FAILED_OR_INSUFFICIENT_FUNDS,
            )
            return payment

        try:
            wallet_id = await self.wallet_service.get_wallet_id(
                payment.customer_id
            )

            await self.wallet_service.hold(
                wallet_id=wallet_id,
                amount=Decimal(str(payment.total_amount)),
                payment_ref=self._payment_uuid(payment),
            )

        except (WalletError, WalletNotFound) as error:
            payment.failure_reason = str(error) or (
                "Wallet could not hold the required funds."
            )

            await self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.FRAUD_CHECK_FAILED_OR_INSUFFICIENT_FUNDS,
            )
            return payment

        await self._record_state_transition(
            payment,
            state_context,
            PaymentEvent.FRAUD_CHECKS_PASSED_AND_FUNDS_AVAILABLE,
        )

        await self._record_state_transition(
            payment,
            state_context,
            PaymentEvent.REQUEST_SENT_TO_BILLER,
        )

        adapter = self.adapter_factory(biller.code)

        biller_request = PaymentRequest(
            payment_ref=self._payment_uuid(payment),
            biller_code=biller.code,
            service_code=service.code,
            amount=amount,
            inputs=input_data,
        )

        try:
            biller_result = await adapter.pay(biller_request)

        except TimeoutError:
            await self._mark_unknown(
                payment,
                state_context,
                datetime.now(timezone.utc),
            )
            return payment

        if biller_result.outcome == PaymentOutcome.CONFIRMED:
            await self._complete_confirmed_payment(
                payment,
                state_context,
                datetime.now(timezone.utc),
            )

        elif biller_result.outcome == PaymentOutcome.REFUSED:
            payment.failure_reason = (
                biller_result.error.message
                if biller_result.error is not None
                else "Biller rejected the payment."
            )

            await self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.BILLER_REFUSED,
            )

            await self._release_wallet_hold(
                payment,
                state_context,
            )

        elif biller_result.outcome == PaymentOutcome.UNKNOWN:
            await self._mark_unknown(
                payment,
                state_context,
                datetime.now(timezone.utc),
            )

        elif biller_result.outcome == PaymentOutcome.ACCEPTED:
            pass

        else:
            raise ValueError(
                f"Unsupported biller outcome: {biller_result.outcome}"
            )

        return payment

    async def apply_biller_result(self, result):
        """Apply a late result (TopUpNet callback) to a payment waiting at the biller.

        Returns True if the result was applied. A payment that is no longer
        waiting (already finished, or unknown reference) is left alone, so a
        duplicate callback changes nothing.
        """
        payment = await self.payment_repository.get_by_reference(
            str(result.payment_ref)
        )

        if payment is None:
            return False

        if payment.status != PaymentStatus.SENT_TO_BILLER.value:
            return False

        now = datetime.now(timezone.utc)
        state_context = PaymentStateContext(payment)

        if result.outcome == PaymentOutcome.CONFIRMED:
            await self._complete_confirmed_payment(payment, state_context, now)

        elif result.outcome == PaymentOutcome.REFUSED:
            payment.failure_reason = (
                result.error.message
                if result.error is not None
                else "Biller rejected the payment."
            )

            await self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.BILLER_REFUSED,
            )

            await self._release_wallet_hold(payment, state_context)
            payment.next_retry_at = None

        else:
            return False

        return True

    async def check_payment_status(self, payment, current_time=None):
        now = current_time or datetime.now(timezone.utc)

        if payment.status != PaymentStatus.UNKNOWN.value:
            return payment

        if payment.next_retry_at is None or payment.next_retry_at > now:
            return payment

        state_context = PaymentStateContext(payment)

        biller, service = (
            await self.biller_catalog_repository.get_biller_for_service(
                payment.service_id
            )
        )

        if biller is None or service is None:
            self._schedule_next_retry(payment, now)
            return payment

        adapter = self.adapter_factory(biller.code)

        try:
            biller_result = await adapter.query_status(
                self._payment_uuid(payment)
            )

        except TimeoutError:
            self._schedule_next_retry(payment, now)
            return payment

        if biller_result.outcome == PaymentOutcome.CONFIRMED:
            await self._complete_confirmed_payment(
                payment,
                state_context,
                now,
            )

        elif biller_result.outcome == PaymentOutcome.REFUSED:
            payment.failure_reason = (
                biller_result.error.message
                if biller_result.error is not None
                else "Biller rejected the payment."
            )

            await self._record_state_transition(
                payment,
                state_context,
                PaymentEvent.BILLER_REFUSED,
            )

            await self._release_wallet_hold(
                payment,
                state_context,
            )

            payment.next_retry_at = None

        elif biller_result.outcome in (
            PaymentOutcome.ACCEPTED,
            PaymentOutcome.UNKNOWN,
        ):
            self._schedule_next_retry(payment, now)

        else:
            raise ValueError(
                f"Unsupported biller outcome: {biller_result.outcome}"
            )

        return payment
