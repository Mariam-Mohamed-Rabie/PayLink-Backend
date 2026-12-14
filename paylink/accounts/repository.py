"""Async persistence for users + customer_profiles + wallet-on-register.

The repository never commits. The caller owns the transaction boundary.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.domain import (
    CustomerProfile,
    PhoneAlreadyRegistered,
    Role,
    User,
    UserNotFound,
    VerificationLevel,
)
from paylink.accounts.models import CustomerProfileModel, UserModel


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_user(
        self,
        *,
        phone: str,
        full_name: str,
        email: str | None,
        password_hash: str,
        role: Role,
    ) -> User:
        row = UserModel(
            phone=phone,
            full_name=full_name,
            email=email,
            password_hash=password_hash,
            role=str(role),
        )
        self._session.add(row)
        try:
            await self._session.flush()
        except IntegrityError as e:
            if "uq_users_phone" in str(e.orig):
                raise PhoneAlreadyRegistered(
                    f"phone {phone} already registered"
                ) from e
            raise
        return self._to_domain(row)

    async def get_by_phone(self, phone: str) -> User | None:
        row = (
            await self._session.execute(
                select(UserModel).where(UserModel.phone == phone)
            )
        ).scalar_one_or_none()
        return self._to_domain(row) if row else None

    async def get_by_id(self, user_id: int) -> User | None:
        row = await self._session.get(UserModel, user_id)
        return self._to_domain(row) if row else None

    async def set_active(self, user_id: int, active: bool) -> User:
        row = await self._session.get(UserModel, user_id)
        if row is None:
            raise UserNotFound(f"user {user_id} not found")
        row.is_active = active
        await self._session.flush()
        return self._to_domain(row)

    async def create_customer_profile(
        self,
        user_id: int,
        level: VerificationLevel = VerificationLevel.BASIC,
        verified_at: datetime | None = None,
    ) -> CustomerProfile:
        row = CustomerProfileModel(
            user_id=user_id,
            role="customer",
            verification_level=str(level),
            verified_at=verified_at,
        )
        self._session.add(row)
        await self._session.flush()
        return self._to_profile(row)

    async def get_customer_profile(self, user_id: int) -> CustomerProfile | None:
        row = await self._session.get(CustomerProfileModel, user_id)
        return self._to_profile(row) if row else None

    async def upgrade_verification(
        self, user_id: int, verified_at: datetime
    ) -> CustomerProfile:
        row = await self._session.get(CustomerProfileModel, user_id)
        if row is None:
            raise UserNotFound(f"user {user_id} has no customer profile")
        if row.verification_level == VerificationLevel.VERIFIED:
            return self._to_profile(row)  # idempotent
        row.verification_level = str(VerificationLevel.VERIFIED)
        row.verified_at = verified_at
        await self._session.flush()
        return self._to_profile(row)

    async def create_wallet(self, user_id: int) -> int:
        """Insert a wallets row. Raw SQL so accounts doesn't import wallet ORM."""
        result = await self._session.execute(
            text(
                "INSERT INTO wallets (user_id) VALUES (:uid) RETURNING id"
            ),
            {"uid": user_id},
        )
        return result.scalar_one()

    # -- internals --

    def _to_domain(self, row: UserModel) -> User:
        return User(
            id=row.id,
            phone=row.phone,
            full_name=row.full_name,
            email=row.email,
            password_hash=row.password_hash,
            role=Role(row.role),
            is_active=row.is_active,
        )

    def _to_profile(self, row: CustomerProfileModel) -> CustomerProfile:
        return CustomerProfile(
            user_id=row.user_id,
            verification_level=VerificationLevel(row.verification_level),
            verified_at=row.verified_at,
        )
