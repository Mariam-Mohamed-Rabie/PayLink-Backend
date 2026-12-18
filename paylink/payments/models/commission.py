
from decimal import Decimal

from sqlalchemy import BigInteger, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from paylink.payments.models.base import PaymentBase as Base


class Commission(Base):
    __tablename__ = "COMMISSION"

    commission_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("PAYMENT.payment_id"),
        unique=True,
        nullable=False,
    )
    agent_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    commission_rate: Mapped[Decimal] = mapped_column(
        Numeric(7, 4), nullable=False
    )
    commission_amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 2), nullable=False
    )
