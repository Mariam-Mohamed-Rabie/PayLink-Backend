"""JWT issuance + FastAPI dependencies for authentication."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.domain import Role, User
from paylink.accounts.repository import UserRepository
from paylink.config import Settings, get_settings
from paylink.db import get_session


class InvalidTokenError(Exception):
    pass


def create_access_token(
    *,
    user_id: int,
    role: Role,
    settings: Settings,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": str(role),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_exp_minutes)).timestamp()),
    }
    return jwt.encode(
        payload, settings.jwt_secret, algorithm=settings.jwt_algorithm
    )


def decode_token(token: str, *, settings: Settings) -> dict:
    try:
        return jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "role"]},
        )
    except jwt.PyJWTError as e:
        raise InvalidTokenError(str(e)) from e


async def get_current_user(
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = decode_token(token, settings=settings)
    except InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from None
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from None
    repo = UserRepository(session)
    user = await repo.get_by_id(user_id)
    # The lookup above autobegins a transaction on the request's session. The
    # services open their own with `session.begin()`, which raises "A
    # transaction is already begun" if one is still open. This read is
    # finished, so close it here.
    await session.rollback()
    if user is None or not user.is_active:
        # Note: A-17 requires blocked users can still log in and view; the
        # 401 here is for tokens referencing a deleted/inactive account,
        # not for the accounts module's own block action.
        # For this module, blocked users still have is_active=False.
        # Per US-FR-29 AC#6 the /auth/me endpoint works for blocked users.
        # We therefore allow is_active=False but 401 on missing user.
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")
    return user


def require_role(*allowed: Role):
    async def dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"requires one of {[r.value for r in allowed]}",
            )
        return user
    return dep
