
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from paylink.payments.models.base import PaymentBase as Base


class Payment(Base):
    __tablename__ = "PAYMENT"

    __table_args__ = (
        UniqueConstraint(
            "customer_id",
            "idempotency_key",
            name="uq_payment_customer_idempotency",
        ),
    )

    payment_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    customer_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("USER.user_id"),
        nullable=False,
    )

    agent_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("USER.user_id"),
        nullable=True,
    )

    service_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("SERVICE.service_id"),
        nullable=False,
    )

    inquiry_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("INQUIRY.inquiry_id"),
        unique=True,
        nullable=True,
    )

    payment_reference: Mapped[str] = mapped_column(
        String,
        unique=True,
        nullable=False,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric,
        nullable=False,
    )

    fee: Mapped[Decimal] = mapped_column(
        Numeric,
        nullable=False,
    )

    total_amount: Mapped[Decimal] = mapped_column(
        Numeric,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    failure_reason: Mapped[str | None] = mapped_column(
    String,
    nullable=True,
    )   
    
    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
