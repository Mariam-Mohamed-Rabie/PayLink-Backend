
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock

from app.core.config import settings
from app.modules.payments.models.payment import Payment
from app.modules.payments.services.fraud_context_provider import (
    DatabaseFraudContextProvider,
)


def create_payment():
    payment = Mock(spec=Payment)
    payment.payment_id = 100
    payment.customer_id = 10
    payment.amount = Decimal("100.00")
    return payment


def test_build_context_returns_correct_fraud_context():
    payment_repository = Mock()
    block_service = Mock()

    payment_repository.get_daily_payment_total.return_value = Decimal(
        "300.00"
    )
    payment_repository.get_recent_payment_count.return_value = 2
    block_service.is_account_blocked.return_value = False

    provider = DatabaseFraudContextProvider(
        payment_repository=payment_repository,
        block_service=block_service,
    )

    payment = create_payment()
    context = provider.build_context(payment)

    assert context.customer_id == 10
    assert context.amount == Decimal("100.00")
    assert context.daily_total == Decimal("300.00")
    assert context.daily_limit == settings.BASIC_DAILY_LIMIT
    assert context.recent_payment_count == 2
    assert context.is_blocked is False
    assert context.velocity_limit == settings.VELOCITY_PAYMENT_LIMIT
    assert (
        context.block_duration_minutes
        == settings.VELOCITY_BLOCK_MINUTES
    )


def test_build_context_excludes_current_payment_from_daily_total():
    payment_repository = Mock()
    block_service = Mock()

    payment_repository.get_daily_payment_total.return_value = Decimal(
        "200.00"
    )
    payment_repository.get_recent_payment_count.return_value = 1
    block_service.is_account_blocked.return_value = False

    provider = DatabaseFraudContextProvider(
        payment_repository=payment_repository,
        block_service=block_service,
    )

    payment = create_payment()
    provider.build_context(payment)

    call_kwargs = (
        payment_repository.get_daily_payment_total.call_args.kwargs
    )

    assert call_kwargs["exclude_payment_id"] == payment.payment_id
    assert call_kwargs["customer_id"] == payment.customer_id


def test_build_context_excludes_current_payment_from_velocity_count():
    payment_repository = Mock()
    block_service = Mock()

    payment_repository.get_daily_payment_total.return_value = Decimal(
        "0.00"
    )
    payment_repository.get_recent_payment_count.return_value = 3
    block_service.is_account_blocked.return_value = False

    provider = DatabaseFraudContextProvider(
        payment_repository=payment_repository,
        block_service=block_service,
    )

    payment = create_payment()
    provider.build_context(payment)

    call_kwargs = (
        payment_repository.get_recent_payment_count.call_args.kwargs
    )

    assert call_kwargs["exclude_payment_id"] == payment.payment_id
    assert call_kwargs["customer_id"] == payment.customer_id
    assert call_kwargs["current_time"] - call_kwargs["window_start"] == (
        timedelta(seconds=settings.VELOCITY_WINDOW_SECONDS)
    )


def test_build_context_detects_blocked_account():
    payment_repository = Mock()
    block_service = Mock()

    payment_repository.get_daily_payment_total.return_value = Decimal(
        "0.00"
    )
    payment_repository.get_recent_payment_count.return_value = 0
    block_service.is_account_blocked.return_value = True

    provider = DatabaseFraudContextProvider(
        payment_repository=payment_repository,
        block_service=block_service,
    )

    context = provider.build_context(create_payment())

    assert context.is_blocked is True


def test_build_context_uses_customer_id_for_block_check():
    payment_repository = Mock()
    block_service = Mock()

    payment_repository.get_daily_payment_total.return_value = Decimal(
        "0.00"
    )
    payment_repository.get_recent_payment_count.return_value = 0

    provider = DatabaseFraudContextProvider(
        payment_repository=payment_repository,
        block_service=block_service,
    )

    provider.build_context(create_payment())

    block_service.is_account_blocked.assert_called_once_with(
        user_id=10
    )
