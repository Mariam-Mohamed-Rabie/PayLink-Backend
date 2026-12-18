
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.payments.models.commission import Commission


class CommissionRepository:

    def __init__(self, session: Session):
        self.session = session

    def get_by_payment_id(
        self,
        payment_id: int,
    ) -> Commission | None:
        statement = select(Commission).where(
            Commission.payment_id == payment_id
        )

        return self.session.execute(
            statement
        ).scalar_one_or_none()

    def create(self, commission: Commission) -> Commission:
        self.session.add(commission)
        self.session.flush()
        return commission
