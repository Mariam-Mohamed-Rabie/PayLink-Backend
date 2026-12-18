
from decimal import Decimal

from app.modules.payments.services.fraud_context import FraudContext
from app.modules.payments.services.fraud_rules.daily_limit_rule import DailyLimitRule


def create_context(daily_total, amount, daily_limit):
    return FraudContext(
        customer_id=1,
        amount=Decimal(amount),
        daily_total=Decimal(daily_total),
        daily_limit=Decimal(daily_limit),
        recent_payment_count=0,
        is_blocked=False
    )


def test_payment_within_daily_limit_is_accepted():
    context = create_context("3000", "1000", "5000")
    rule = DailyLimitRule()

    assert rule.check(context) is True


def test_payment_exceeding_daily_limit_is_rejected():
    context = create_context("4000", "1500", "5000")
    rule = DailyLimitRule()

    assert rule.check(context) is False
    assert context.rejection_reason is not None


def test_payment_exactly_at_daily_limit_is_accepted():
    context = create_context("4000", "1000", "5000")
    rule = DailyLimitRule()

    assert rule.check(context) is True


def test_verified_account_uses_higher_limit():
    context = create_context("25000", "5000", "30000")
    rule = DailyLimitRule()

    assert rule.check(context) is True


def test_verified_account_exceeding_limit_is_rejected():
    context = create_context("29000", "1500", "30000")
    rule = DailyLimitRule()

    assert rule.check(context) is False
    assert context.rejection_reason is not None
