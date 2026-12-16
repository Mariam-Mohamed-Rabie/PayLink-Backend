
from decimal import Decimal

from tests.mocks.mock_block_service import MockBlockService

from app.modules.payments.services.fraud_context import FraudContext
from app.modules.payments.services.fraud_rules.account_block_rule import (
    AccountBlockRule,
)


def create_context():
    return FraudContext(
        customer_id=1,
        amount=Decimal(100),
        daily_total=Decimal(0),
        daily_limit=Decimal(5000),
        recent_payment_count=0,
        is_blocked=False,
        velocity_limit=5,
        block_duration_minutes=10
    )


def test_unblocked_account_is_allowed():
    block_service = MockBlockService()
    rule = AccountBlockRule(block_service)
    context = create_context()

    result = rule.check(context)

    assert result is True
    assert context.is_blocked is False


def test_blocked_account_is_rejected():
    block_service = MockBlockService()

    block_service.block_account(
        user_id=1,
        duration_minutes=10,
        reason="Velocity limit exceeded"
    )

    rule = AccountBlockRule(block_service)
    context = create_context()

    result = rule.check(context)

    assert result is False
    assert context.is_blocked is True


def test_blocked_account_has_rejection_reason():
    block_service = MockBlockService()

    block_service.block_account(
        user_id=1,
        duration_minutes=10,
        reason="Velocity limit exceeded"
    )

    rule = AccountBlockRule(block_service)
    context = create_context()

    rule.check(context)

    assert context.rejection_reason is not None


def test_another_customer_is_not_blocked():
    block_service = MockBlockService()

    block_service.block_account(
        user_id=2,
        duration_minutes=10,
        reason="Velocity limit exceeded"
    )

    rule = AccountBlockRule(block_service)
    context = create_context()

    result = rule.check(context)

    assert result is True
