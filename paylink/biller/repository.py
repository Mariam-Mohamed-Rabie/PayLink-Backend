"""Async persistence for the Biller Catalog aggregate."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.biller.domain import (
    Biller,
    BillerNotFound,
    BillerService,
    CategoryNotFound,
    DuplicateFieldName,
    DuplicateServiceCode,
    FieldType,
    InvalidCode,
    ServiceField,
    ServiceNotFound,
    _validate_amount_range,
)
from paylink.biller.models import (
    BillerCategoryModel,
    BillerModel,
    BillerServiceFieldModel,
    BillerServiceModel,
)


class BillerCatalogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- reads --

    async def load_biller(self, biller_id: int) -> Biller | None:
        row = await self._session.get(BillerModel, biller_id)
        if row is None:
            return None
        return await self._build(row)

    async def load_all_billers(self) -> list[Biller]:
        rows = (
            await self._session.execute(select(BillerModel).order_by(BillerModel.id))
        ).scalars().all()
        return [await self._build(r) for r in rows]

    async def list_active_billers(self) -> list[Biller]:
        rows = (
            await self._session.execute(
                select(BillerModel)
                .where(BillerModel.is_active.is_(True))
                .order_by(BillerModel.id)
            )
        ).scalars().all()
        return [await self._build(r) for r in rows]

    async def list_active_categories(self) -> list[dict]:
        rows = (
            await self._session.execute(
                select(BillerCategoryModel)
                .where(BillerCategoryModel.is_active.is_(True))
                .order_by(BillerCategoryModel.id)
            )
        ).scalars().all()
        return [{"id": r.id, "code": r.code, "name": r.name} for r in rows]

    async def get_biller_for_service(
        self, service_id: int
    ) -> tuple[Biller | None, BillerService | None]:
        service_row = await self._session.get(BillerServiceModel, service_id)
        if service_row is None:
            return None, None
        biller = await self.load_biller(service_row.biller_id)
        if biller is None:
            return None, None
        for s in biller.services:
            if s.id == service_id:
                return biller, s
        return biller, None

    # -- admin writes --

    async def _require_category(self, category_id: int) -> None:
        if await self._session.get(BillerCategoryModel, category_id) is None:
            raise CategoryNotFound(f"category {category_id} not found")

    async def create_biller(
        self, *, category_id: int, code: str, name: str
    ) -> Biller:
        await self._require_category(category_id)
        row = BillerModel(category_id=category_id, code=code, name=name)
        self._session.add(row)
        try:
            await self._session.flush()
        except IntegrityError as e:
            if "uq_billers_code" in str(e.orig):
                raise InvalidCode(f"biller code {code!r} already exists") from e
            raise
        return await self._build(row)

    async def update_biller(
        self, biller_id: int, *, name: str | None, category_id: int | None
    ) -> Biller:
        row = await self._session.get(BillerModel, biller_id)
        if row is None:
            raise BillerNotFound(f"biller {biller_id} not found")
        if name is not None:
            row.name = name
        if category_id is not None:
            await self._require_category(category_id)
            row.category_id = category_id
        await self._session.flush()
        return await self._build(row)

    async def disable_biller(self, biller_id: int) -> Biller:
        row = await self._session.get(BillerModel, biller_id)
        if row is None:
            raise BillerNotFound(f"biller {biller_id} not found")
        row.is_active = False
        await self._session.flush()
        return await self._build(row)

    async def create_service(
        self,
        biller_id: int,
        *,
        code: str,
        name: str,
        min_amount,
        max_amount,
        fields: list[ServiceField],
    ) -> Biller:
        _validate_amount_range(min_amount, max_amount)
        if await self._session.get(BillerModel, biller_id) is None:
            raise BillerNotFound(f"biller {biller_id} not found")
        service = BillerServiceModel(
            biller_id=biller_id,
            code=code,
            name=name,
            min_amount=min_amount,
            max_amount=max_amount,
        )
        self._session.add(service)
        try:
            await self._session.flush()
        except IntegrityError as e:
            if "uq_biller_services_code" in str(e.orig):
                raise DuplicateServiceCode(
                    f"service code {code!r} already exists in this biller"
                ) from e
            raise
        for i, f in enumerate(fields):
            self._session.add(
                BillerServiceFieldModel(
                    service_id=service.id,
                    name=f.name,
                    label=f.label,
                    field_type=str(f.field_type),
                    is_required=f.is_required,
                    display_order=f.display_order or i,
                )
            )
        try:
            await self._session.flush()
        except IntegrityError as e:
            if "uq_service_fields_name" in str(e.orig):
                raise DuplicateFieldName(
                    "duplicate field name in service"
                ) from e
            raise
        biller = await self.load_biller(biller_id)
        assert biller is not None
        return biller

    async def update_service(
        self,
        service_id: int,
        *,
        name: str | None,
        min_amount,
        max_amount,
    ) -> Biller:
        row = await self._session.get(BillerServiceModel, service_id)
        if row is None:
            raise ServiceNotFound(f"service {service_id} not found")
        _validate_amount_range(
            min_amount if min_amount is not None else row.min_amount,
            max_amount if max_amount is not None else row.max_amount,
        )
        if name is not None:
            row.name = name
        if min_amount is not None:
            row.min_amount = min_amount
        if max_amount is not None:
            row.max_amount = max_amount
        await self._session.flush()
        biller = await self.load_biller(row.biller_id)
        assert biller is not None
        return biller

    async def disable_service(self, service_id: int) -> Biller:
        row = await self._session.get(BillerServiceModel, service_id)
        if row is None:
            raise ServiceNotFound(f"service {service_id} not found")
        row.is_active = False
        await self._session.flush()
        biller = await self.load_biller(row.biller_id)
        assert biller is not None
        return biller

    # -- internals --

    async def _build(self, row: BillerModel) -> Biller:
        services = await self._load_services(row.id)
        return Biller(
            id=row.id,
            category_id=row.category_id,
            code=row.code,
            name=row.name,
            is_active=row.is_active,
            services=tuple(services),
        )

    async def _load_services(self, biller_id: int) -> list[BillerService]:
        rows = (
            await self._session.execute(
                select(BillerServiceModel)
                .where(BillerServiceModel.biller_id == biller_id)
                .order_by(BillerServiceModel.id)
            )
        ).scalars().all()
        services = []
        for r in rows:
            fields = await self._load_fields(r.id)
            services.append(
                BillerService(
                    id=r.id,
                    biller_id=r.biller_id,
                    code=r.code,
                    name=r.name,
                    min_amount=r.min_amount,
                    max_amount=r.max_amount,
                    is_active=r.is_active,
                    fields=tuple(fields),
                )
            )
        return services

    async def _load_fields(self, service_id: int) -> list[ServiceField]:
        rows = (
            await self._session.execute(
                select(BillerServiceFieldModel)
                .where(BillerServiceFieldModel.service_id == service_id)
                .order_by(
                    BillerServiceFieldModel.display_order,
                    BillerServiceFieldModel.id,
                )
            )
        ).scalars().all()
        return [
            ServiceField(
                name=r.name,
                label=r.label,
                field_type=FieldType(r.field_type),
                is_required=r.is_required,
                display_order=r.display_order,
            )
            for r in rows
        ]
