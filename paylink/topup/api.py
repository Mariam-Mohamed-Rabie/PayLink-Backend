"""FastAPI routes for Top-up."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import get_current_user, require_role
from paylink.accounts.domain import Role, User
from paylink.config import Settings, get_settings
from paylink.db import get_session
from paylink.topup.domain import (
    CustomerNotFound,
    Forbidden,
    InvalidCardNumber,
    InvalidTopupAmount,
    InvalidTopupState,
    TopupError,
    TopupNotFound,
)
from paylink.topup.schemas import (
    AgentCashTopupIn,
    CardTopupIn,
    TopupOut,
)
from paylink.topup.service import TopupService
from paylink.wallet.domain import InvalidAmount as WalletInvalidAmount
from paylink.wallet.repository import WalletNotFound


router = APIRouter(prefix="/topups", tags=["topups"])
_agent_only = require_role(Role.AGENT)


def _service(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TopupService:
    return TopupService(session, settings)


def _http_from_domain(e: Exception) -> HTTPException:
    if isinstance(e, (InvalidCardNumber, InvalidTopupAmount,
                      WalletInvalidAmount)):
        return HTTPException(400, {"code": "invalid_input", "message": str(e)})
    if isinstance(e, Forbidden):
        return HTTPException(403, {"code": "forbidden", "message": str(e)})
    if isinstance(e, (WalletNotFound, CustomerNotFound, TopupNotFound)):
        return HTTPException(404, {"code": "not_found", "message": str(e)})
    if isinstance(e, InvalidTopupState):
        return HTTPException(409, {"code": "invalid_state", "message": str(e)})
    return HTTPException(500, {"code": "internal", "message": "internal error"})


@router.post("/card", response_model=TopupOut, status_code=201)
async def card_topup(
    payload: CardTopupIn,
    current: User = Depends(get_current_user),
    svc: TopupService = Depends(_service),
):
    try:
        req = await svc.card_topup(
            customer_id=current.id,
            card_number=payload.card_number,
            amount=payload.amount,
        )
    except TopupError as e:
        raise _http_from_domain(e) from e
    except Exception as e:
        raise _http_from_domain(e) from e
    return TopupOut.model_validate(req)


@router.post("/agent-cash", response_model=TopupOut, status_code=201)
async def agent_cash_topup(
    payload: AgentCashTopupIn,
    current: User = Depends(_agent_only),
    svc: TopupService = Depends(_service),
):
    try:
        req = await svc.agent_cash_topup(
            agent_id=current.id,
            customer_phone=payload.customer_phone,
            amount=payload.amount,
        )
    except TopupError as e:
        raise _http_from_domain(e) from e
    return TopupOut.model_validate(req)


@router.get("/mine", response_model=list[TopupOut])
async def my_topups(
    current: User = Depends(get_current_user),
    svc: TopupService = Depends(_service),
):
    rows = await svc.list_mine(user_id=current.id)
    return [TopupOut.model_validate(r) for r in rows]


@router.get("/{topup_id}", response_model=TopupOut)
async def get_topup(
    topup_id: int,
    current: User = Depends(get_current_user),
    svc: TopupService = Depends(_service),
):
    try:
        req = await svc.get_topup(
            topup_id=topup_id, requesting_user_id=current.id
        )
    except TopupError as e:
        raise _http_from_domain(e) from e
    return TopupOut.model_validate(req)
