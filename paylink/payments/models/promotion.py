
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from paylink.payments.models.base import PaymentBase as Base


class Promotion(Base):
    __tablename__ = "PROMOTION"

    promotion_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    biller_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("BILLER.biller_id"),
        nullable=False,
    )

    code: Mapped[str] = mapped_column(
        String,
        unique=True,
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    discount_type: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    discount_value: Mapped[Decimal] = mapped_column(
        Numeric,
        nullable=False,
    )

    max_discount: Mapped[Decimal | None] = mapped_column(
        Numeric,
        nullable=True,
    )

    start_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    end_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
