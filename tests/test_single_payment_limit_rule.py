
from decimal import Decimal

from app.modules.payments.services.fraud_context import FraudContext
from app.modules.payments.services.fraud_rules.single_payment_limit_rule import (
    SinglePaymentLimitRule,
)


def create_context(amount):
    return FraudContext(
        customer_id=1,
        amount=Decimal(amount),
        daily_total=Decimal(0),
        daily_limit=Decimal(5000),
        recent_payment_count=0,
        is_blocked=False
    )


def create_rule():
    return SinglePaymentLimitRule(
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00")
    )


def test_payment_below_minimum_is_rejected():
    context = create_context("4.99")
    rule = create_rule()

    result = rule.check(context)

    assert result is False
    assert context.rejection_reason is not None


def test_payment_above_maximum_is_rejected():
    context = create_context("10000.01")
    rule = create_rule()

    result = rule.check(context)

    assert result is False
    assert context.rejection_reason is not None


def test_payment_at_minimum_is_accepted():
    context = create_context("5.00")
    rule = create_rule()

    result = rule.check(context)

    assert result is True
    assert context.rejection_reason is None


def test_payment_at_maximum_is_accepted():
    context = create_context("10000.00")
    rule = create_rule()

    result = rule.check(context)

    assert result is True
    assert context.rejection_reason is None


def test_payment_between_limits_is_accepted():
    context = create_context("500.00")
    rule = create_rule()

    result = rule.check(context)

    assert result is True
    assert context.rejection_reason is None
