"""FastAPI routes for Refund."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import get_current_user, require_role
from paylink.accounts.domain import Role, User
from paylink.db import get_session
from paylink.refund.domain import (
    Forbidden,
    ForbiddenRole,
    InvalidRefundAmount,
    InvalidRefundReason,
    InvalidRefundState,
    PaymentNotRefundable,
    PaymentNotFound,
    RefundAlreadyRequested,
    RefundError,
    RefundNotFound,
)
from paylink.refund.ports import (
    AlwaysCompletedPaymentLookup,
    PaymentLookupPort,
)
from paylink.refund.schemas import RefundOut, RefundRejectIn, RefundRequestIn
from paylink.refund.service import RefundService
from paylink.wallet.repository import WalletNotFound


router = APIRouter(prefix="/refunds", tags=["refunds"])
_support_or_admin = require_role(Role.SUPPORT, Role.ADMIN)


# Override this in tests with a fake port.
def _payment_port() -> PaymentLookupPort:
    return AlwaysCompletedPaymentLookup()


def _service(
    session: AsyncSession = Depends(get_session),
    port: PaymentLookupPort = Depends(_payment_port),
) -> RefundService:
    return RefundService(session, port)


def _http_from_domain(e: Exception) -> HTTPException:
    if isinstance(e, (InvalidRefundAmount, InvalidRefundReason)):
        return HTTPException(400, {"code": "invalid_input", "message": str(e)})
    if isinstance(e, (Forbidden, ForbiddenRole)):
        return HTTPException(403, {"code": "forbidden", "message": str(e)})
    if isinstance(e, (RefundNotFound, PaymentNotFound)):
        return HTTPException(404, {"code": "not_found", "message": str(e)})
    if isinstance(e, RefundAlreadyRequested):
        return HTTPException(409, {"code": "duplicate", "message": str(e)})
    if isinstance(e, (PaymentNotRefundable, InvalidRefundState)):
        return HTTPException(422, {"code": "not_processable", "message": str(e)})
    if isinstance(e, WalletNotFound):
        return HTTPException(404, {"code": "wallet_not_found", "message": str(e)})
    return HTTPException(500, {"code": "internal", "message": "internal error"})


@router.post("", response_model=RefundOut, status_code=201)
async def request_refund(
    payload: RefundRequestIn,
    current: User = Depends(get_current_user),
    svc: RefundService = Depends(_service),
):
    try:
        req = await svc.request_refund(
            customer_id=current.id,
            payment_ref=payload.payment_ref,
            reason=payload.reason,
        )
    except RefundError as e:
        raise _http_from_domain(e) from e
    except Exception as e:
        raise _http_from_domain(e) from e
    return RefundOut.model_validate(req)


@router.get("/mine", response_model=list[RefundOut])
async def my_refunds(
    current: User = Depends(get_current_user),
    svc: RefundService = Depends(_service),
):
    rows = await svc.list_mine(user_id=current.id)
    return [RefundOut.model_validate(r) for r in rows]


@router.get("/pending", response_model=list[RefundOut])
async def pending_refunds(
    current: User = Depends(_support_or_admin),
    svc: RefundService = Depends(_service),
):
    rows = await svc.list_pending(reviewer_role=current.role)
    return [RefundOut.model_validate(r) for r in rows]


@router.get("/{refund_id}", response_model=RefundOut)
async def get_refund(
    refund_id: int,
    current: User = Depends(get_current_user),
    svc: RefundService = Depends(_service),
):
    try:
        req = await svc.get_refund(
            refund_id=refund_id,
            requesting_user_id=current.id,
            role=current.role,
        )
    except RefundError as e:
        raise _http_from_domain(e) from e
    return RefundOut.model_validate(req)


@router.post("/{refund_id}/approve", response_model=RefundOut)
async def approve_refund(
    refund_id: int,
    current: User = Depends(_support_or_admin),
    svc: RefundService = Depends(_service),
):
    try:
        req = await svc.approve_refund(
            refund_id=refund_id,
            reviewer_id=current.id,
            reviewer_role=current.role,
        )
    except RefundError as e:
        raise _http_from_domain(e) from e
    return RefundOut.model_validate(req)


@router.post("/{refund_id}/reject", response_model=RefundOut)
async def reject_refund(
    refund_id: int,
    payload: RefundRejectIn = RefundRejectIn(),
    current: User = Depends(_support_or_admin),
    svc: RefundService = Depends(_service),
):
    try:
        req = await svc.reject_refund(
            refund_id=refund_id,
            reviewer_id=current.id,
            reviewer_role=current.role,
            review_note=payload.review_note,
        )
    except RefundError as e:
        raise _http_from_domain(e) from e
    return RefundOut.model_validate(req)
