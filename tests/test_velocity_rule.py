
from decimal import Decimal

from tests.mocks.mock_block_service import MockBlockService

from app.modules.payments.services.fraud_context import FraudContext
from app.modules.payments.services.fraud_rules.velocity_rule import VelocityRule


def create_context(recent_payment_count):
    return FraudContext(
        customer_id=1,
        amount=Decimal(100),
        daily_total=Decimal(0),
        daily_limit=Decimal(5000),
        recent_payment_count=recent_payment_count,
        is_blocked=False,
        velocity_limit=5,
        block_duration_minutes=10
    )


def test_five_payments_are_allowed():
    block_service = MockBlockService()
    rule = VelocityRule(block_service)
    context = create_context(4)

    result = rule.check(context)

    assert result is True
    assert block_service.blocked_accounts == []


def test_sixth_payment_triggers_block():
    block_service = MockBlockService()
    rule = VelocityRule(block_service)
    context = create_context(5)

    result = rule.check(context)

    assert result is False
    assert context.is_blocked is True
    assert len(block_service.blocked_accounts) == 1


def test_block_duration_is_ten_minutes():
    block_service = MockBlockService()
    rule = VelocityRule(block_service)
    context = create_context(5)

    rule.check(context)

    block = block_service.blocked_accounts[0]

    assert block["duration_minutes"] == 10


def test_block_has_correct_customer_id():
    block_service = MockBlockService()
    rule = VelocityRule(block_service)
    context = create_context(5)

    rule.check(context)

    block = block_service.blocked_accounts[0]

    assert block["user_id"] == 1


def test_velocity_rejection_has_reason():
    block_service = MockBlockService()
    rule = VelocityRule(block_service)
    context = create_context(5)

    result = rule.check(context)

    assert result is False
    assert context.rejection_reason is not None
