"""Biller Catalog service: business logic + A-09 amount validation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.domain import Role
from paylink.audit import record_audit
from paylink.biller.domain import (
    Biller,
    BillerNotFound,
    ServiceField,
    ServiceNotFound,
)
from paylink.biller.domain import validate_amount as _validate_amount
from paylink.biller.repository import BillerCatalogRepository


@dataclass(frozen=True)
class CustomerFacingService:
    id: int
    code: str
    name: str
    effective_min_amount: Decimal
    effective_max_amount: Decimal
    required_fields: tuple[ServiceField, ...]


@dataclass(frozen=True)
class CustomerFacingBiller:
    id: int
    code: str
    name: str
    category_id: int
    services: tuple[CustomerFacingService, ...]


class BillerCatalogService:
    def __init__(
        self,
        session: AsyncSession,
        global_min_amount: Decimal = Decimal("5.00"),
        global_max_amount: Decimal = Decimal("10000.00"),
    ) -> None:
        self._session = session
        self._repo = BillerCatalogRepository(session)
        self._global_min = global_min_amount
        self._global_max = global_max_amount

    # -- customer reads --

    async def list_for_customer(self) -> list[CustomerFacingBiller]:
        billers = await self._repo.list_active_billers()
        return [self._to_customer_view(b) for b in billers]

    async def get_for_customer(self, biller_id: int) -> CustomerFacingBiller:
        biller = await self._repo.load_biller(biller_id)
        if biller is None or not biller.is_active:
            raise BillerNotFound(f"biller {biller_id} not found")
        return self._to_customer_view(biller)

    async def list_categories(self) -> list[dict]:
        return await self._repo.list_active_categories()

    # -- admin writes --

    async def create_biller(
        self, *, category_id: int, code: str, name: str, actor: tuple[int, Role] | None = None
    ) -> Biller:
        async with self._session.begin():
            biller = await self._repo.create_biller(
                category_id=category_id, code=code, name=name
            )
            await self._audit(actor, "admin.biller.create", "biller", biller.id,
                              {"code": code, "name": name})
            return biller

    async def update_biller(
        self, biller_id: int, *, name: str | None = None, category_id: int | None = None,
        actor: tuple[int, Role] | None = None,
    ) -> Biller:
        async with self._session.begin():
            biller = await self._repo.update_biller(
                biller_id, name=name, category_id=category_id
            )
            await self._audit(actor, "admin.biller.update", "biller", biller_id,
                              {"name": name, "category_id": category_id})
            return biller

    async def disable_biller(
        self, biller_id: int, *, actor: tuple[int, Role] | None = None
    ) -> Biller:
        async with self._session.begin():
            biller = await self._repo.disable_biller(biller_id)
            await self._audit(actor, "admin.biller.disable", "biller", biller_id)
            return biller

    async def create_service(
        self,
        biller_id: int,
        *,
        code: str,
        name: str,
        min_amount: Decimal,
        max_amount: Decimal,
        fields: list[ServiceField],
        actor: tuple[int, Role] | None = None,
    ) -> Biller:
        async with self._session.begin():
            biller = await self._repo.create_service(
                biller_id,
                code=code,
                name=name,
                min_amount=min_amount,
                max_amount=max_amount,
                fields=fields,
            )
            await self._audit(actor, "admin.service.create", "biller", biller_id,
                              {"code": code, "min": min_amount, "max": max_amount})
            return biller

    async def update_service(
        self,
        service_id: int,
        *,
        name: str | None = None,
        min_amount: Decimal | None = None,
        max_amount: Decimal | None = None,
        actor: tuple[int, Role] | None = None,
    ) -> Biller:
        async with self._session.begin():
            biller = await self._repo.update_service(
                service_id, name=name, min_amount=min_amount, max_amount=max_amount
            )
            await self._audit(actor, "admin.service.update", "service", service_id,
                              {"name": name, "min": min_amount, "max": max_amount})
            return biller

    async def disable_service(
        self, service_id: int, *, actor: tuple[int, Role] | None = None
    ) -> Biller:
        async with self._session.begin():
            biller = await self._repo.disable_service(service_id)
            await self._audit(actor, "admin.service.disable", "service", service_id)
            return biller

    # -- payment-facing read --

    async def validate_amount(self, service_id: int, amount: Decimal) -> None:
        biller, service = await self._repo.get_biller_for_service(service_id)
        if biller is None or service is None:
            raise ServiceNotFound(f"service {service_id} not found")
        _validate_amount(
            service, biller, amount, self._global_min, self._global_max
        )

    # -- internals --

    async def _audit(
        self, actor: tuple[int, Role] | None, action: str, entity_type: str,
        entity_id: int, details: dict | None = None,
    ) -> None:
        actor_id, actor_role = actor if actor else (None, None)
        await record_audit(
            self._session, actor_id=actor_id, actor_role=actor_role, action=action,
            entity_type=entity_type, entity_id=entity_id, details=details,
        )

    def _to_customer_view(self, biller: Biller) -> CustomerFacingBiller:
        services = []
        for s in biller.active_services():
            services.append(
                CustomerFacingService(
                    id=s.id,
                    code=s.code,
                    name=s.name,
                    effective_min_amount=s.effective_min(self._global_min),
                    effective_max_amount=s.effective_max(self._global_max),
                    required_fields=s.required_fields(),
                )
            )
        return CustomerFacingBiller(
            id=biller.id,
            code=biller.code,
            name=biller.name,
            category_id=biller.category_id,
            services=tuple(services),
        )
