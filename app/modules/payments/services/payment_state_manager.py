from abc import ABC, abstractmethod
from enum import Enum


class PaymentStatus(str, Enum):
    INITIATED = "Initiated"
    FUNDS_HELD = "FundsHeld"
    SENT_TO_BILLER = "SentToBiller"
    COMPLETED = "Completed"
    FAILED = "Failed"
    UNKNOWN = "Unknown"
    REJECTED = "Rejected"
    REFUNDED = "Refunded"


class PaymentEvent(str, Enum):
    FRAUD_CHECKS_PASSED_AND_FUNDS_AVAILABLE = "fraud_checks_passed_and_funds_available"
    FRAUD_CHECK_FAILED_OR_INSUFFICIENT_FUNDS = "fraud_check_failed_or_insufficient_funds"

    REQUEST_SENT_TO_BILLER = "request_sent_to_biller"

    BILLER_CONFIRMED = "biller_confirmed"
    BILLER_REFUSED = "biller_refused"
    TIMEOUT = "timeout"

    RECONCILIATION_NOT_FOUND = "reconciliation_not_found"

    HOLD_RELEASED = "hold_released"


class InvalidPaymentTransition(Exception):
    pass


class PaymentState(ABC):

    @property
    @abstractmethod
    def status(self) -> PaymentStatus:
        pass

    @abstractmethod
    def handle_event(self, context, event: PaymentEvent):
        pass

    def reject_event(self, event):
        raise InvalidPaymentTransition(
            f"Event '{event.value}' is not allowed "
            f"while payment is in '{self.status.value}' state."
        )


class InitiatedState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.INITIATED

    def handle_event(self, context, event):
        if event == PaymentEvent.FRAUD_CHECKS_PASSED_AND_FUNDS_AVAILABLE:
            context.set_state(FundsHeldState())

        elif event == PaymentEvent.FRAUD_CHECK_FAILED_OR_INSUFFICIENT_FUNDS:
            context.set_state(RejectedState())

        else:
            self.reject_event(event)


class FundsHeldState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.FUNDS_HELD

    def handle_event(self, context, event):
        if event == PaymentEvent.REQUEST_SENT_TO_BILLER:
            context.set_state(SentToBillerState())

        else:
            self.reject_event(event)


class SentToBillerState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.SENT_TO_BILLER

    def handle_event(self, context, event):
        if event == PaymentEvent.BILLER_CONFIRMED:
            context.set_state(CompletedState())

        elif event == PaymentEvent.BILLER_REFUSED:
            context.set_state(FailedState())

        elif event == PaymentEvent.TIMEOUT:
            context.set_state(UnknownState())

        else:
            self.reject_event(event)


class UnknownState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.UNKNOWN

    def handle_event(self, context, event):
        if event == PaymentEvent.BILLER_CONFIRMED:
            context.set_state(CompletedState())

        elif event == PaymentEvent.BILLER_REFUSED:
            context.set_state(FailedState())

        elif event == PaymentEvent.RECONCILIATION_NOT_FOUND:
            context.set_state(FailedState())

        else:
            self.reject_event(event)


class FailedState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.FAILED

    def handle_event(self, context, event):
        if event == PaymentEvent.HOLD_RELEASED:
            context.set_state(RefundedState())

        else:
            self.reject_event(event)


class CompletedState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.COMPLETED

    def handle_event(self, context, event):
        self.reject_event(event)


class RejectedState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.REJECTED

    def handle_event(self, context, event):
        self.reject_event(event)


class RefundedState(PaymentState):

    @property
    def status(self):
        return PaymentStatus.REFUNDED

    def handle_event(self, context, event):
        self.reject_event(event)


class PaymentStateContext:

    STATE_CLASSES = {
        status: state_class
        for status, state_class in [
            (PaymentStatus.INITIATED, InitiatedState),
            (PaymentStatus.FUNDS_HELD, FundsHeldState),
            (PaymentStatus.SENT_TO_BILLER, SentToBillerState),
            (PaymentStatus.COMPLETED, CompletedState),
            (PaymentStatus.FAILED, FailedState),
            (PaymentStatus.UNKNOWN, UnknownState),
            (PaymentStatus.REJECTED, RejectedState),
            (PaymentStatus.REFUNDED, RefundedState),
        ]
    }

    def __init__(self, payment):
        self.payment = payment

        try:
            current_status = PaymentStatus(payment.status)
            state_class = self.STATE_CLASSES[current_status]
        except (ValueError, KeyError):
            raise ValueError(
                f"Invalid payment status: {payment.status}"
            )

        self._state = state_class()

    @property
    def current_state(self):
        return self._state.status

    def set_state(self, new_state: PaymentState):
        self._state = new_state
        self.payment.status = new_state.status.value

    def handle_event(self, event: PaymentEvent):
        if not isinstance(event, PaymentEvent):
            raise ValueError("Invalid payment event.")

        self._state.handle_event(self, event)
