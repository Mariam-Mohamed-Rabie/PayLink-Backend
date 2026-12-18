
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Column, Integer, Table, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.connection import Base
from app.modules.payments.models.promotion import Promotion
from app.modules.payments.repositories.promotion_repository import (
    PromotionRepository,
)


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # Temporary BILLER table for testing the Promotion foreign key.
    Table(
        "BILLER",
        Base.metadata,
        Column("biller_id", Integer, primary_key=True),
        extend_existing=True,
    )

    Base.metadata.create_all(
        engine,
        tables=[
            Base.metadata.tables["BILLER"],
            Promotion.__table__,
        ],
    )

    try:
        with Session(engine) as test_session:
            yield test_session
    finally:
        engine.dispose()


def create_promotion(
    session,
    biller_id,
    start_at,
    end_at,
    is_active=True,
):
    promotion = Promotion(
        biller_id=biller_id,
        code=f"PROMO-{biller_id}",
        discount_type="FIXED",
        discount_value=Decimal("0.00"),
        start_at=start_at,
        end_at=end_at,
        is_active=is_active,
    )

    session.add(promotion)
    session.commit()

    return promotion


def test_get_active_promotion(session):
    now = datetime(2026, 12, 16, 12, 0)

    promotion = create_promotion(
        session,
        biller_id=1,
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(hours=1),
    )

    repository = PromotionRepository(session)

    result = repository.get_active_promotion(1, now)

    assert result is not None
    assert result.promotion_id == promotion.promotion_id


def test_returns_none_when_promotion_is_expired(session):
    now = datetime(2026, 12, 16, 12, 0)

    create_promotion(
        session,
        biller_id=1,
        start_at=now - timedelta(hours=2),
        end_at=now - timedelta(hours=1),
    )

    repository = PromotionRepository(session)

    result = repository.get_active_promotion(1, now)

    assert result is None


def test_returns_none_when_promotion_is_inactive(session):
    now = datetime(2026, 12, 16, 12, 0)

    create_promotion(
        session,
        biller_id=1,
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(hours=1),
        is_active=False,
    )

    repository = PromotionRepository(session)

    result = repository.get_active_promotion(1, now)

    assert result is None


def test_returns_none_for_different_biller(session):
    now = datetime(2026, 12, 16, 12, 0)

    create_promotion(
        session,
        biller_id=1,
        start_at=now - timedelta(hours=1),
        end_at=now + timedelta(hours=1),
    )

    repository = PromotionRepository(session)

    result = repository.get_active_promotion(2, now)

    assert result is None
