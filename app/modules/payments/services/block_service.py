
from datetime import datetime, timedelta

from app.modules.payments.models.account_block import AccountBlock


class BlockService:

    def __init__(self, block_repository):
        self.block_repository = block_repository

    def is_account_blocked(self, user_id: int) -> bool:
        current_time = datetime.now()

        return self.block_repository.is_account_blocked(
            user_id=user_id,
            current_time=current_time,
        )

    def block_account(
        self,
        user_id: int,
        duration_minutes: int,
        reason: str,
    ) -> AccountBlock | None:
        if duration_minutes <= 0:
            raise ValueError("Block duration must be greater than zero.")

        current_time = datetime.now()

        existing_block = self.block_repository.get_active_block(
            user_id=user_id,
            current_time=current_time,
        )

        if existing_block is not None:
            return existing_block

        block = AccountBlock(
            user_id=user_id,
            block_type="Temporary",
            reason=reason,
            started_at=current_time,
            expires_at=current_time + timedelta(
                minutes=duration_minutes
            ),
        )

        return self.block_repository.create(block)
