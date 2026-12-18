
from decimal import Decimal
from unittest.mock import Mock

from app.modules.payments.services.commission_service import (
    CommissionService,
)


def test_create_commission_calculates_40_percent():
    repository = Mock()
    repository.get_by_payment_id.return_value = None
    repository.create.side_effect = lambda commission: commission
    service = CommissionService(repository)

    payment = Mock()
    payment.payment_id = 101
    payment.agent_id = 20
    payment.fee = Decimal("2.50")

    result = service.create_commission(payment)

    assert result.agent_id == 20
    assert result.payment_id == 101
    assert result.commission_rate == Decimal("0.40")
    assert result.commission_amount == Decimal("1.00")

    repository.create.assert_called_once()


def test_create_commission_skips_payment_without_agent():
    repository = Mock()
    service = CommissionService(repository)

    payment = Mock()
    payment.agent_id = None

    result = service.create_commission(payment)

    assert result is None
    repository.get_by_payment_id.assert_not_called()
    repository.create.assert_not_called()


def test_create_commission_does_not_duplicate_existing_commission():
    existing_commission = Mock()

    repository = Mock()
    repository.get_by_payment_id.return_value = existing_commission

    service = CommissionService(repository)

    payment = Mock()
    payment.payment_id = 101
    payment.agent_id = 20
    payment.fee = Decimal("2.50")

    result = service.create_commission(payment)

    assert result is existing_commission
    repository.create.assert_not_called()
