from types import SimpleNamespace

import pytest

from app.modules.payments.services.payment_state_manager import (
    InvalidPaymentTransition,
    PaymentEvent,
    PaymentStateContext,
    PaymentStatus,
)


def create_payment(status):
    return SimpleNamespace(status=status.value)


def test_initial_state():
    payment = create_payment(PaymentStatus.INITIATED)
    context = PaymentStateContext(payment)

    assert context.current_state == PaymentStatus.INITIATED


@pytest.mark.parametrize(
    "initial_state, event, expected_state",
    [
        # Initiated transitions
        (
            PaymentStatus.INITIATED,
            PaymentEvent.FRAUD_CHECKS_PASSED_AND_FUNDS_AVAILABLE,
            PaymentStatus.FUNDS_HELD,
        ),
        (
            PaymentStatus.INITIATED,
            PaymentEvent.FRAUD_CHECK_FAILED_OR_INSUFFICIENT_FUNDS,
            PaymentStatus.REJECTED,
        ),

        # FundsHeld transition
        (
            PaymentStatus.FUNDS_HELD,
            PaymentEvent.REQUEST_SENT_TO_BILLER,
            PaymentStatus.SENT_TO_BILLER,
        ),

        # SentToBiller transitions
        (
            PaymentStatus.SENT_TO_BILLER,
            PaymentEvent.BILLER_CONFIRMED,
            PaymentStatus.COMPLETED,
        ),
        (
            PaymentStatus.SENT_TO_BILLER,
            PaymentEvent.BILLER_REFUSED,
            PaymentStatus.FAILED,
        ),
        (
            PaymentStatus.SENT_TO_BILLER,
            PaymentEvent.TIMEOUT,
            PaymentStatus.UNKNOWN,
        ),

        # Unknown transitions
        (
            PaymentStatus.UNKNOWN,
            PaymentEvent.BILLER_CONFIRMED,
            PaymentStatus.COMPLETED,
        ),
        (
            PaymentStatus.UNKNOWN,
            PaymentEvent.BILLER_REFUSED,
            PaymentStatus.FAILED,
        ),
        (
            PaymentStatus.UNKNOWN,
            PaymentEvent.RECONCILIATION_NOT_FOUND,
            PaymentStatus.FAILED,
        ),

        # Failed transition
        (
            PaymentStatus.FAILED,
            PaymentEvent.HOLD_RELEASED,
            PaymentStatus.REFUNDED,
        ),
    ],
)
def test_allowed_transitions(initial_state, event, expected_state):
    payment = create_payment(initial_state)
    context = PaymentStateContext(payment)

    context.handle_event(event)

    assert context.current_state == expected_state
    assert payment.status == expected_state.value


@pytest.mark.parametrize(
    "initial_state, event",
    [
        # Completed is final
        (
            PaymentStatus.COMPLETED,
            PaymentEvent.BILLER_REFUSED,
        ),

        # Rejected is final
        (
            PaymentStatus.REJECTED,
            PaymentEvent.HOLD_RELEASED,
        ),

        # Refunded is final
        (
            PaymentStatus.REFUNDED,
            PaymentEvent.BILLER_CONFIRMED,
        ),

        # Unknown cannot be refunded directly
        (
            PaymentStatus.UNKNOWN,
            PaymentEvent.HOLD_RELEASED,
        ),

        # Failed cannot return to SentToBiller
        (
            PaymentStatus.FAILED,
            PaymentEvent.REQUEST_SENT_TO_BILLER,
        ),

        # Initiated cannot skip FundsHeld
        (
            PaymentStatus.INITIATED,
            PaymentEvent.REQUEST_SENT_TO_BILLER,
        ),
    ],
)
def test_forbidden_transitions(initial_state, event):
    payment = create_payment(initial_state)
    context = PaymentStateContext(payment)

    with pytest.raises(InvalidPaymentTransition):
        context.handle_event(event)

    assert context.current_state == initial_state
    assert payment.status == initial_state.value


def test_invalid_event():
    payment = create_payment(PaymentStatus.INITIATED)
    context = PaymentStateContext(payment)

    with pytest.raises(TypeError):
        context.handle_event("invalid_event")

    assert context.current_state == PaymentStatus.INITIATED


def test_invalid_initial_state():
    payment = SimpleNamespace(status="InvalidState")

    with pytest.raises(ValueError):
        PaymentStateContext(payment)
