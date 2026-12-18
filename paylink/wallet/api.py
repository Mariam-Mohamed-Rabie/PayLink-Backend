"""FastAPI routes for the Wallet (read side).

Money-moving operations (hold / release / charge / commission) are NOT exposed
over HTTP on purpose: they are called in-process by the payment module through
WalletService / WalletPort. Customers can only top up (see /topups) or get a
refund approved (see /refunds).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import get_current_user, require_role
from paylink.accounts.domain import Role, User
from paylink.db import get_session
from paylink.wallet.repository import WalletNotFound
from paylink.wallet.schemas import BalanceOut, LedgerEntryOut
from paylink.wallet.service import WalletService

router = APIRouter(prefix="/wallets", tags=["wallets"])
_support_or_admin = require_role(Role.SUPPORT, Role.ADMIN)

_NOT_FOUND = {404: {"description": "The user has no wallet."}}


def _service(session: AsyncSession = Depends(get_session)) -> WalletService:
    return WalletService(session)


def _not_found(e: WalletNotFound) -> HTTPException:
    return HTTPException(404, {"code": "wallet_not_found", "message": str(e)})


@router.get(
    "/me",
    response_model=BalanceOut,
    summary="My wallet balance",
    description="Available and held balance, derived from the ledger. Any authenticated user.",
    responses=_NOT_FOUND,
)
async def my_balance(
    current: User = Depends(get_current_user),
    svc: WalletService = Depends(_service),
):
    try:
        return BalanceOut.model_validate(await svc.get_summary_for_user(current.id))
    except WalletNotFound as e:
        raise _not_found(e) from e


@router.get(
    "/me/transactions",
    response_model=list[LedgerEntryOut],
    summary="My transaction history",
    description="Ledger entries, newest first. Any authenticated user.",
    responses=_NOT_FOUND,
)
async def my_transactions(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current: User = Depends(get_current_user),
    svc: WalletService = Depends(_service),
):
    try:
        rows = await svc.history_for_user(current.id, limit=limit, offset=offset)
    except WalletNotFound as e:
        raise _not_found(e) from e
    return [LedgerEntryOut.model_validate(r) for r in rows]


@router.get(
    "/users/{user_id}",
    response_model=BalanceOut,
    summary="A user's wallet balance (support/admin)",
    description="Roles: support, admin.",
    responses=_NOT_FOUND,
)
async def user_balance(
    user_id: int,
    _: User = Depends(_support_or_admin),
    svc: WalletService = Depends(_service),
):
    try:
        return BalanceOut.model_validate(await svc.get_summary_for_user(user_id))
    except WalletNotFound as e:
        raise _not_found(e) from e


@router.get(
    "/users/{user_id}/transactions",
    response_model=list[LedgerEntryOut],
    summary="A user's transaction history (support/admin)",
    description="Roles: support, admin. Ledger entries, newest first.",
    responses=_NOT_FOUND,
)
async def user_transactions(
    user_id: int,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: User = Depends(_support_or_admin),
    svc: WalletService = Depends(_service),
):
    try:
        rows = await svc.history_for_user(user_id, limit=limit, offset=offset)
    except WalletNotFound as e:
        raise _not_found(e) from e
    return [LedgerEntryOut.model_validate(r) for r in rows]
