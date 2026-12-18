
from unittest.mock import Mock

from app.modules.payments.repositories.commission_repository import (
    CommissionRepository,
)


def test_create_commission():
    session = Mock()
    repository = CommissionRepository(session)
    commission = Mock()

    result = repository.create(commission)

    session.add.assert_called_once_with(commission)
    session.flush.assert_called_once()
    assert result is commission


def test_get_commission_by_payment_id():
    session = Mock()
    repository = CommissionRepository(session)
    commission = Mock()

    session.execute.return_value.scalar_one_or_none.return_value = (
        commission
    )

    result = repository.get_by_payment_id(101)

    assert result is commission
    session.execute.assert_called_once()
