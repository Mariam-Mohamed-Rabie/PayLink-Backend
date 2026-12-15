"""SQLAlchemy models mirroring V2 topup_requests."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    DateTime,
    Identity,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# NOTE: foreign keys of topup_requests (to users, wallets, ledger_entries) are enforced
# by the migration, not declared here: those tables live in other modules'
# metadata, and declaring them makes SQLAlchemy raise NoReferencedTableError.


class Base(DeclarativeBase):
    pass


class TopupRequestModel(Base):
    __tablename__ = "topup_requests"
    __table_args__ = (UniqueConstraint("ledger_entry_id"),)

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    wallet_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )
    customer_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )
    method: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 2), nullable=False)
    card_last4: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    ledger_entry_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
