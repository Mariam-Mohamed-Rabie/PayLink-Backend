from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.payments.models.service import Service


class ServiceRepository:

    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, service_id: int) -> Service | None:
        statement = select(Service).where(
            Service.service_id == service_id
        )

        return self.session.execute(statement).scalar_one_or_none()
