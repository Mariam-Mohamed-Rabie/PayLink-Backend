
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.payments.models.promotion import Promotion


class PromotionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_active_promotion(
        self,
        biller_id: int,
        current_time: datetime,
    ) -> Promotion | None:
        statement = select(Promotion).where(
            Promotion.biller_id == biller_id,
            Promotion.is_active.is_(True),
            Promotion.start_at <= current_time,
            Promotion.end_at >= current_time,
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()
