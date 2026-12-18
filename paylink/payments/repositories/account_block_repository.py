
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.payments.models.account_block import AccountBlock


class AccountBlockRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_active_block(
        self,
        user_id: int,
        current_time: datetime,
    ) -> AccountBlock | None:
        statement = (
            select(AccountBlock)
            .where(
                AccountBlock.user_id == user_id,
                AccountBlock.ended_at.is_(None),
                or_(
                    AccountBlock.expires_at.is_(None),
                    AccountBlock.expires_at > current_time,
                ),
            )
            .order_by(AccountBlock.started_at.desc())
        )

        result = await self.session.execute(statement)
        return result.scalars().first()

    async def is_account_blocked(
        self,
        user_id: int,
        current_time: datetime,
    ) -> bool:
        block = await self.get_active_block(
            user_id=user_id,
            current_time=current_time,
        )
        return block is not None

    async def create(self, block: AccountBlock) -> AccountBlock:
        self.session.add(block)
        await self.session.flush()
        return block
