
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.payments.models.account_block import AccountBlock


class AccountBlockRepository:

    def __init__(self, session: Session):
        self.session = session

    def get_active_block(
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

        return self.session.execute(statement).scalars().first()

    def is_account_blocked(
        self,
        user_id: int,
        current_time: datetime,
    ) -> bool:
        return self.get_active_block(user_id, current_time) is not None

    def create(self, block: AccountBlock) -> AccountBlock:
        self.session.add(block)
        self.session.flush()
        return block
