from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from paylink.payments.models.base import PaymentBase as Base


class Service(Base):
    __tablename__ = "SERVICE"

    service_id: Mapped[int] = mapped_column(primary_key=True)
    biller_id: Mapped[int] = mapped_column(
        ForeignKey("BILLER.biller_id"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    min_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    max_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
