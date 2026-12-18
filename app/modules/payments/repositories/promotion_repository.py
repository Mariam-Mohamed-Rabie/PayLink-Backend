
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.payments.models.promotion import Promotion


class PromotionRepository:

    def __init__(self, session: Session):
        self.session = session

    def get_active_promotion(
        self,
        biller_id: int,
        current_time: datetime,
    ) -> Promotion | None:

        statement = select(Promotion).where(
            Promotion.biller_id == biller_id,
            Promotion.is_active.is_(True),
            Promotion.start_at <= current_time,
            Promotion.end_at >= current_time,
        )

        return self.session.execute(
            statement
        ).scalar_one_or_none()
