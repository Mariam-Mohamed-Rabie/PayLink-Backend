
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.payments.models.commission import Commission


class CommissionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_payment_id(
        self,
        payment_id: int,
    ) -> Commission | None:
        statement = select(Commission).where(
            Commission.payment_id == payment_id
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create(self, commission: Commission) -> Commission:
        self.session.add(commission)
        await self.session.flush()
        return commission
