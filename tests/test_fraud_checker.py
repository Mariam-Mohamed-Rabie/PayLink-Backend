
from decimal import Decimal

from tests.mocks.mock_block_service import MockBlockService

from app.modules.payments.services.fraud_checker import FraudChecker
from app.modules.payments.services.fraud_context import FraudContext


def create_context(amount="100", daily_total="0", recent_count=0):
    return FraudContext(
        customer_id=1,
        amount=Decimal(amount),
        daily_total=Decimal(daily_total),
        daily_limit=Decimal(5000),
        recent_payment_count=recent_count,
        is_blocked=False,
        velocity_limit=5,
        block_duration_minutes=10
    )


def create_checker():
    return FraudChecker(
        min_amount=Decimal(5),
        max_amount=Decimal(10000),
        block_service=MockBlockService()
    )


def test_valid_payment_passes_all_rules():
    checker = create_checker()
    context = create_context()

    assert checker.check_payment(context) is True


def test_invalid_single_payment_stops_chain():
    checker = create_checker()
    context = create_context(amount="4")

    assert checker.check_payment(context) is False
    assert context.rejection_reason is not None


def test_daily_limit_exceeded_stops_chain():
    checker = create_checker()
    context = create_context(
        amount="1500",
        daily_total="4000"
    )

    assert checker.check_payment(context) is False


def test_velocity_limit_triggers_block():
    checker = create_checker()
    context = create_context(recent_count=5)

    assert checker.check_payment(context) is False
    assert context.is_blocked is True
