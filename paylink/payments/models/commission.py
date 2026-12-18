
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from paylink.payments.models.base import PaymentBase as Base


class Commission(Base):
    __tablename__ = "COMMISSION"

    commission_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    payment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("PAYMENT.payment_id"),
        unique=True,
        nullable=False,
    )

    agent_id: Mapped[int] = mapped_column(
    Integer,
    ForeignKey("USER.user_id"),
    nullable=False,
    )
    
    commission_rate: Mapped[Decimal] = mapped_column(
        Numeric,
        nullable=False,
    )

    commission_amount: Mapped[Decimal] = mapped_column(
        Numeric,
        nullable=False,
    )
