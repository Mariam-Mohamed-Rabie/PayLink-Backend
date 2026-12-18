
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from paylink.payments.models.base import PaymentBase as Base


class PaymentStateHistory(Base):
    __tablename__ = "PAYMENT_STATE_HISTORY"

    history_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    payment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("PAYMENT.payment_id"),
        nullable=False,
    )

    from_state: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )

    to_state: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    changed_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )
