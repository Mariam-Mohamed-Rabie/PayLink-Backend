"""FastAPI routes for Biller Catalog.

Customer routes: any authenticated user. Admin routes: role ``admin`` only.
Authentication is the JWT dependency from the accounts module.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import get_current_user, require_role
from paylink.accounts.domain import Role, User
from paylink.biller.domain import (
    BillerDisabled,
    BillerError,
    BillerNotFound,
    BillNotPayable,
    CategoryNotFound,
    DuplicateFieldName,
    DuplicateServiceCode,
    FieldType,
    InvalidAmountRange,
    InvalidCode,
    InvalidFieldName,
    InvalidFieldType,
    ServiceDisabled,
    ServiceField,
    ServiceNotFound,
)
from paylink.biller.schemas import (
    BillerIn,
    BillerOut,
    BillerUpdateIn,
    CategoryOut,
    CustomerBillerOut,
    FieldOut,
    ServiceIn,
    ServiceOut,
    ServiceUpdateIn,
)
from paylink.biller.service import BillerCatalogService
from paylink.db import get_session

customer_router = APIRouter(prefix="/billers", tags=["billers"])
admin_router = APIRouter(prefix="/admin/billers", tags=["admin: billers"])


# --- auth ------------------------------------------------------------------

_any_auth = get_current_user
_admin_only = require_role(Role.ADMIN)


# --- helpers ---------------------------------------------------------------

def _service(session: AsyncSession = Depends(get_session)) -> BillerCatalogService:
    return BillerCatalogService(session)


def _field_out(f: ServiceField) -> FieldOut:
    return FieldOut(
        name=f.name,
        label=f.label,
        field_type=str(f.field_type),
        is_required=f.is_required,
        display_order=f.display_order,
    )


def _service_out(s) -> ServiceOut:
    return ServiceOut(
        id=s.id,
        biller_id=s.biller_id,
        code=s.code,
        name=s.name,
        min_amount=s.min_amount,
        max_amount=s.max_amount,
        is_active=s.is_active,
        fields=[_field_out(f) for f in s.fields],
    )


def _biller_out(b) -> BillerOut:
    return BillerOut(
        id=b.id,
        category_id=b.category_id,
        code=b.code,
        name=b.name,
        is_active=b.is_active,
        services=[_service_out(s) for s in b.services],
    )


def _customer_biller_out(b) -> CustomerBillerOut:
    return CustomerBillerOut(
        id=b.id,
        code=b.code,
        name=b.name,
        category_id=b.category_id,
        services=[
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "effective_min_amount": s.effective_min_amount,
                "effective_max_amount": s.effective_max_amount,
                "required_fields": [_field_out(f) for f in s.required_fields],
            }
            for s in b.services
        ],
    )


def _http_from_domain(e: Exception) -> HTTPException:
    if isinstance(e, (BillerNotFound, ServiceNotFound, CategoryNotFound)):
        return HTTPException(404, str(e))
    if isinstance(e, (BillNotPayable, BillerDisabled, ServiceDisabled)):
        return HTTPException(422, str(e))
    if isinstance(
        e,
        (InvalidCode, InvalidFieldName, InvalidAmountRange, InvalidFieldType),
    ):
        return HTTPException(400, str(e))
    if isinstance(e, (DuplicateServiceCode, DuplicateFieldName)):
        return HTTPException(409, str(e))
    return HTTPException(500, "internal error")


def _fields_from_in(payload: list) -> list[ServiceField]:
    return [
        ServiceField(
            name=f.name,
            label=f.label,
            field_type=FieldType(f.field_type),
            is_required=f.is_required,
            display_order=f.display_order,
        )
        for f in payload
    ]


# --- customer endpoints ----------------------------------------------------

@customer_router.get("/biller-categories", response_model=list[CategoryOut])
async def list_categories(
    svc: BillerCatalogService = Depends(_service),
    _: User = Depends(_any_auth),
):
    return await svc.list_categories()


@customer_router.get("", response_model=list[CustomerBillerOut])
async def list_billers(
    svc: BillerCatalogService = Depends(_service),
    _: User = Depends(_any_auth),
):
    billers = await svc.list_for_customer()
    return [_customer_biller_out(b) for b in billers]


@customer_router.get("/{biller_id}", response_model=CustomerBillerOut)
async def get_biller(
    biller_id: int,
    svc: BillerCatalogService = Depends(_service),
    _: User = Depends(_any_auth),
):
    try:
        b = await svc.get_for_customer(biller_id)
    except BillerError as e:
        raise _http_from_domain(e) from e
    return _customer_biller_out(b)


# --- admin endpoints -------------------------------------------------------

@admin_router.get("", response_model=list[BillerOut])
async def admin_list_billers(
    svc: BillerCatalogService = Depends(_service),
    _: User = Depends(_admin_only),
):
    async with svc._session.begin():
        billers = await svc._repo.load_all_billers()
    return [_biller_out(b) for b in billers]


@admin_router.post("", response_model=BillerOut, status_code=201)
async def admin_create_biller(
    payload: BillerIn,
    svc: BillerCatalogService = Depends(_service),
    admin: User = Depends(_admin_only),
):
    try:
        b = await svc.create_biller(
            category_id=payload.category_id, code=payload.code, name=payload.name,
            actor=(admin.id, admin.role),
        )
    except BillerError as e:
        raise _http_from_domain(e) from e
    return _biller_out(b)


@admin_router.patch("/{biller_id}", response_model=BillerOut)
async def admin_update_biller(
    biller_id: int,
    payload: BillerUpdateIn,
    svc: BillerCatalogService = Depends(_service),
    admin: User = Depends(_admin_only),
):
    try:
        b = await svc.update_biller(
            biller_id, name=payload.name, category_id=payload.category_id,
            actor=(admin.id, admin.role),
        )
    except BillerError as e:
        raise _http_from_domain(e) from e
    return _biller_out(b)


@admin_router.delete("/{biller_id}", response_model=BillerOut)
async def admin_disable_biller(
    biller_id: int,
    svc: BillerCatalogService = Depends(_service),
    admin: User = Depends(_admin_only),
):
    try:
        b = await svc.disable_biller(biller_id, actor=(admin.id, admin.role))
    except BillerError as e:
        raise _http_from_domain(e) from e
    return _biller_out(b)


@admin_router.post("/{biller_id}/services", response_model=BillerOut, status_code=201)
async def admin_create_service(
    biller_id: int,
    payload: ServiceIn,
    svc: BillerCatalogService = Depends(_service),
    admin: User = Depends(_admin_only),
):
    try:
        b = await svc.create_service(
            biller_id,
            code=payload.code,
            name=payload.name,
            min_amount=payload.min_amount,
            max_amount=payload.max_amount,
            fields=_fields_from_in(payload.fields),
            actor=(admin.id, admin.role),
        )
    except BillerError as e:
        raise _http_from_domain(e) from e
    return _biller_out(b)


@admin_router.patch("/services/{service_id}", response_model=BillerOut)
async def admin_update_service(
    service_id: int,
    payload: ServiceUpdateIn,
    svc: BillerCatalogService = Depends(_service),
    admin: User = Depends(_admin_only),
):
    try:
        b = await svc.update_service(
            service_id,
            name=payload.name,
            min_amount=payload.min_amount,
            max_amount=payload.max_amount,
            actor=(admin.id, admin.role),
        )
    except BillerError as e:
        raise _http_from_domain(e) from e
    return _biller_out(b)


@admin_router.delete("/services/{service_id}", response_model=BillerOut)
async def admin_disable_service(
    service_id: int,
    svc: BillerCatalogService = Depends(_service),
    admin: User = Depends(_admin_only),
):
    try:
        b = await svc.disable_service(service_id, actor=(admin.id, admin.role))
    except BillerError as e:
        raise _http_from_domain(e) from e
    return _biller_out(b)
