
from datetime import timedelta
from unittest.mock import Mock

import pytest

from app.modules.payments.services.block_service import BlockService


def test_block_account_creates_temporary_block():
    repository = Mock()
    repository.get_active_block.return_value = None
    repository.create.side_effect = lambda block: block

    service = BlockService(repository)

    result = service.block_account(
        user_id=10,
        duration_minutes=10,
        reason="Exceeded payment velocity limit.",
    )

    repository.create.assert_called_once()

    created_block = repository.create.call_args.args[0]

    assert result is created_block
    assert created_block.user_id == 10
    assert created_block.block_type == "Temporary"
    assert created_block.reason == "Exceeded payment velocity limit."
    assert created_block.expires_at - created_block.started_at == timedelta(
        minutes=10
    )
    assert created_block.ended_at is None


def test_is_account_blocked_returns_true_when_block_exists():
    repository = Mock()
    repository.is_account_blocked.return_value = True

    service = BlockService(repository)

    result = service.is_account_blocked(user_id=10)

    assert result is True
    repository.is_account_blocked.assert_called_once()


def test_is_account_blocked_returns_false_when_no_block_exists():
    repository = Mock()
    repository.is_account_blocked.return_value = False

    service = BlockService(repository)

    result = service.is_account_blocked(user_id=10)

    assert result is False
    repository.is_account_blocked.assert_called_once()


def test_block_account_does_not_create_duplicate_active_block():
    repository = Mock()
    existing_block = Mock()
    repository.get_active_block.return_value = existing_block

    service = BlockService(repository)

    result = service.block_account(
        user_id=10,
        duration_minutes=10,
        reason="Exceeded payment velocity limit.",
    )

    assert result is existing_block
    repository.create.assert_not_called()


@pytest.mark.parametrize("duration", [0, -1])
def test_block_account_rejects_invalid_duration(duration):
    repository = Mock()
    service = BlockService(repository)

    with pytest.raises(ValueError, match="Block duration"):
        service.block_account(
            user_id=10,
            duration_minutes=duration,
            reason="Invalid duration",
        )

    repository.create.assert_not_called()
