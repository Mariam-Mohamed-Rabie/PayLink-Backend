"""FastAPI routes for Accounts."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import get_current_user, require_role
from paylink.accounts.domain import (
    AccountsError,
    CannotBlockSelf,
    ForbiddenRole,
    InvalidCredentials,
    InvalidFullName,
    InvalidPassword,
    InvalidPhone,
    InvalidVerification,
    PhoneAlreadyRegistered,
    Role,
    User,
    UserNotFound,
)
from paylink.accounts.schemas import (
    CustomerProfileOut,
    LoginIn,
    RegisterIn,
    TokenOut,
    UserOut,
)
from paylink.accounts.service import AccountsService
from paylink.config import Settings, get_settings
from paylink.db import get_session

auth_router = APIRouter(prefix="/auth", tags=["auth"])
accounts_router = APIRouter(prefix="/accounts", tags=["accounts"])


def _service(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> AccountsService:
    return AccountsService(session, settings)


def _http_from_domain(e: Exception) -> HTTPException:
    if isinstance(e, InvalidCredentials):
        return HTTPException(401, {"code": "invalid_credentials", "message": str(e)})
    if isinstance(e, (InvalidPhone, InvalidPassword, InvalidFullName, InvalidVerification)):
        return HTTPException(400, {"code": "invalid_input", "message": str(e)})
    if isinstance(e, ForbiddenRole):
        return HTTPException(403, {"code": "forbidden", "message": str(e)})
    if isinstance(e, CannotBlockSelf):
        return HTTPException(403, {"code": "forbidden", "message": str(e)})
    if isinstance(e, UserNotFound):
        return HTTPException(404, {"code": "not_found", "message": str(e)})
    if isinstance(e, PhoneAlreadyRegistered):
        return HTTPException(409, {"code": "phone_taken", "message": str(e)})
    return HTTPException(500, {"code": "internal", "message": "internal error"})


# --- public auth endpoints -------------------------------------------------

@auth_router.post("/register", response_model=UserOut, status_code=201)
async def register(payload: RegisterIn, svc: AccountsService = Depends(_service)):
    try:
        user = await svc.register(
            phone=payload.phone,
            password=payload.password,
            full_name=payload.full_name,
            email=payload.email,
        )
    except AccountsError as e:
        raise _http_from_domain(e) from e
    return UserOut.model_validate(user)


@auth_router.post("/login", response_model=TokenOut)
async def login(
    payload: LoginIn,
    svc: AccountsService = Depends(_service),
    settings: Settings = Depends(get_settings),
):
    try:
        token = await svc.login(phone=payload.phone, password=payload.password)
    except AccountsError as e:
        raise _http_from_domain(e) from e
    return TokenOut(
        access_token=token,
        token_type="bearer",
        expires_in=settings.jwt_exp_minutes * 60,
    )


@auth_router.get("/me", response_model=UserOut)
async def me(current: User = Depends(get_current_user)):
    return UserOut.model_validate(current)


# --- support/admin endpoints ----------------------------------------------

_support_or_admin = require_role(Role.SUPPORT, Role.ADMIN)


@accounts_router.post(
    "/users/{user_id}/verify", response_model=CustomerProfileOut
)
async def verify_user(
    user_id: int,
    current: User = Depends(_support_or_admin),
    svc: AccountsService = Depends(_service),
):
    try:
        profile = await svc.upgrade_verification(
            user_id=user_id, actor_role=current.role, actor_id=current.id
        )
    except AccountsError as e:
        raise _http_from_domain(e) from e
    return CustomerProfileOut.model_validate(profile)


@accounts_router.post("/users/{user_id}/block", response_model=UserOut)
async def block_user(
    user_id: int,
    current: User = Depends(_support_or_admin),
    svc: AccountsService = Depends(_service),
):
    try:
        user = await svc.block_user(
            user_id=user_id, actor_id=current.id, actor_role=current.role
        )
    except AccountsError as e:
        raise _http_from_domain(e) from e
    return UserOut.model_validate(user)


@accounts_router.post("/users/{user_id}/unblock", response_model=UserOut)
async def unblock_user(
    user_id: int,
    current: User = Depends(_support_or_admin),
    svc: AccountsService = Depends(_service),
):
    try:
        user = await svc.unblock_user(
            user_id=user_id, actor_role=current.role, actor_id=current.id
        )
    except AccountsError as e:
        raise _http_from_domain(e) from e
    return UserOut.model_validate(user)
