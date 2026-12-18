
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.biller.domain import BillerService
from paylink.biller.repository import BillerCatalogRepository


class ServiceRepository:
    def __init__(self, session: AsyncSession):
        self._repository = BillerCatalogRepository(session)

    async def get_by_id(self, service_id: int) -> BillerService | None:
        _, service = await self._repository.get_biller_for_service(service_id)
        return service
