"""SQLAlchemy 2.0 models for the wallet tables.

These mirror migrations/V1__init.sql column for column. The schema itself is
owned by that migration: CHECK constraints, UNIQUE constraints, indexes and
triggers live there and are not re-declared here.

NOTE on foreign keys:
- ledger_entries.wallet_id -> wallets.id is declared as a ForeignKey because
  both tables are in this module's metadata.
- wallets.user_id -> users.id is NOT declared as an ORM ForeignKey because
  the users table belongs to the accounts module and is not in this metadata.
  The FK still exists in the database (enforced by V1__init.sql), so referential
  integrity is guaranteed at the DB level. Do not run Base.metadata.create_all()
  in production; always apply the migration instead.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID as PyUUID

from sqlalchemy import (
    BigInteger,
    CHAR,
    DateTime,
    ForeignKey,
    Identity,
    Numeric,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class WalletModel(Base):
    __tablename__ = "wallets"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # FK to users(id) is enforced by the database; see module docstring.
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, server_default="EGP")
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Deliberately NO balance column: balances are derived from ledger_entries.


class LedgerEntryModel(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    wallet_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("wallets.id", ondelete="RESTRICT"), nullable=False
    )
    bucket: Mapped[str] = mapped_column(Text, nullable=False)
    signed_amount: Mapped[Decimal] = mapped_column(Numeric(19, 2), nullable=False)
    entry_type: Mapped[str] = mapped_column(Text, nullable=False)
    payment_ref: Mapped[PyUUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
