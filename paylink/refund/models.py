"""SQLAlchemy model mirroring V1 refund_requests."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID as PyUUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    Identity,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# NOTE: foreign keys of refund_requests (to users, wallets, ledger_entries) are enforced
# by the migration, not declared here: those tables live in other modules'
# metadata, and declaring them makes SQLAlchemy raise NoReferencedTableError.


class Base(DeclarativeBase):
    pass


class RefundRequestModel(Base):
    __tablename__ = "refund_requests"
    __table_args__ = (UniqueConstraint("refund_ledger_entry_id"),)

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    payment_ref: Mapped[PyUUID] = mapped_column(Uuid, nullable=False)
    wallet_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )
    requested_by: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    reviewed_by: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    refund_ledger_entry_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
