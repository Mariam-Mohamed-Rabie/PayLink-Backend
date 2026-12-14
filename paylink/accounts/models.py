"""SQLAlchemy models mirroring V1__init.sql users + customer_profiles."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Identity,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    phone: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CustomerProfileModel(Base):
    __tablename__ = "customer_profiles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "role"], ["users.id", "users.role"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("user_id", name="uq_customer_profiles_user"),
        CheckConstraint("role = 'customer'", name="ck_customer_profiles_role"),
        CheckConstraint(
            "verification_level IN ('basic', 'verified')",
            name="ck_customer_profiles_level",
        ),
        CheckConstraint(
            "(verification_level = 'verified') = (verified_at IS NOT NULL)",
            name="ck_customer_profiles_verified_at",
        ),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    role: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="customer"
    )
    verification_level: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="basic"
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
