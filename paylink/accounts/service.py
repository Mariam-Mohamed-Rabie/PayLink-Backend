"""Accounts service: register, login, upgrade, block, unblock."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import create_access_token
from paylink.accounts.domain import (
    CustomerProfile,
    InvalidCredentials,
    Role,
    User,
    UserNotFound,
    can_upgrade_verification,
    validate_password,
    validate_phone,
)
from paylink.accounts.passwords import hash_password, verify_password
from paylink.accounts.repository import UserRepository
from paylink.audit import record_audit
from paylink.config import Settings


class AccountsService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = UserRepository(session)

    # -- public operations --

    async def register(
        self,
        *,
        phone: str,
        password: str,
        full_name: str,
        email: str | None = None,
    ) -> User:
        validate_phone(phone)
        validate_password(password)
        pw_hash = hash_password(password, rounds=self._settings.bcrypt_rounds)
        async with self._session.begin():
            user = await self._repo.create_user(
                phone=phone,
                full_name=full_name,
                email=email,
                password_hash=pw_hash,
                role=Role.CUSTOMER,  # NEVER accept role from caller
            )
            await self._repo.create_customer_profile(user.id)
            await self._repo.create_wallet(user.id)
        return user

    async def login(self, *, phone: str, password: str) -> str:
        user = await self._repo.get_by_phone(phone)
        # Same error for unknown phone and wrong password: no user enumeration.
        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentials("invalid phone or password")
        # A-17: blocked users can still log in.
        return create_access_token(
            user_id=user.id, role=user.role, settings=self._settings
        )

    async def get_user(self, user_id: int) -> User:
        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise UserNotFound(f"user {user_id} not found")
        return user

    # -- admin/support operations --

    async def upgrade_verification(
        self, *, user_id: int, actor_role: Role, actor_id: int | None = None
    ) -> CustomerProfile:
        if not can_upgrade_verification(actor_role):
            from paylink.accounts.domain import ForbiddenRole

            raise ForbiddenRole("only support or admin may upgrade verification")
        async with self._session.begin():
            profile = await self._repo.get_customer_profile(user_id)
            if profile is None:
                raise UserNotFound(f"user {user_id} has no customer profile")
            if profile.verification_level.value == "verified":
                return profile  # idempotent
            upgraded = await self._repo.upgrade_verification(
                user_id, datetime.now(timezone.utc)
            )
            await record_audit(
                self._session, actor_id=actor_id, actor_role=actor_role,
                action="admin.account.verify", entity_type="user", entity_id=user_id,
            )
            return upgraded

    async def block_user(self, *, user_id: int, actor_id: int, actor_role: Role) -> User:
        from paylink.accounts.domain import CannotBlockSelf, ForbiddenRole

        if actor_role not in (Role.SUPPORT, Role.ADMIN):
            raise ForbiddenRole("only support or admin may block")
        if actor_id == user_id:
            raise CannotBlockSelf("cannot block yourself")
        async with self._session.begin():
            target = await self._repo.get_by_id(user_id)
            if target is None:
                raise UserNotFound(f"user {user_id} not found")
            if target.role is Role.ADMIN:
                raise ForbiddenRole("cannot block an admin")
            if not target.is_active:
                return target  # idempotent
            blocked = await self._repo.set_active(user_id, False)
            await record_audit(
                self._session, actor_id=actor_id, actor_role=actor_role,
                action="admin.account.block", entity_type="user", entity_id=user_id,
            )
            return blocked

    async def unblock_user(
        self, *, user_id: int, actor_role: Role, actor_id: int | None = None
    ) -> User:
        from paylink.accounts.domain import ForbiddenRole

        if actor_role not in (Role.SUPPORT, Role.ADMIN):
            raise ForbiddenRole("only support or admin may unblock")
        async with self._session.begin():
            target = await self._repo.get_by_id(user_id)
            if target is None:
                raise UserNotFound(f"user {user_id} not found")
            if target.is_active:
                return target  # idempotent
            unblocked = await self._repo.set_active(user_id, True)
            await record_audit(
                self._session, actor_id=actor_id, actor_role=actor_role,
                action="admin.account.unblock", entity_type="user", entity_id=user_id,
            )
            return unblocked
