
from collections.abc import Generator
from decimal import Decimal

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.connection import SessionLocal
from app.modules.payments.clients.biller_client import BillerClient
from app.modules.payments.clients.wallet_client import WalletClient
from app.modules.payments.repositories.account_block_repository import (
    AccountBlockRepository,
)
from app.modules.payments.repositories.commission_repository import (
    CommissionRepository,
)
from app.modules.payments.repositories.payment_repository import (
    PaymentRepository,
)
from app.modules.payments.repositories.promotion_repository import (
    PromotionRepository,
)
from app.modules.payments.repositories.service_repository import (
    ServiceRepository,
)
from app.modules.payments.services.block_service import BlockService
from app.modules.payments.services.commission_service import (
    CommissionService,
)
from app.modules.payments.services.fee_calculator import (
    FeeCalculator,
    FixedFeeStrategy,
    PercentageFeeStrategy,
    TieredFeeStrategy,
)
from app.modules.payments.services.fraud_checker import FraudChecker
from app.modules.payments.services.fraud_context_provider import (
    DatabaseFraudContextProvider,
)
from app.modules.payments.services.payment_service import PaymentService


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def get_wallet_client(request: Request) -> WalletClient:
    client = getattr(request.app.state, "wallet_client", None)

    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Wallet service is not configured.",
        )

    return client


def get_biller_client(request: Request) -> BillerClient:
    client = getattr(request.app.state, "biller_client", None)

    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Biller service is not configured.",
        )

    return client


def get_payment_service(
    db: Session = Depends(get_db),
    wallet_client: WalletClient = Depends(get_wallet_client),
    biller_client: BillerClient = Depends(get_biller_client),
) -> PaymentService:

    payment_repository = PaymentRepository(db)
    service_repository = ServiceRepository(db)
    promotion_repository = PromotionRepository(db)
    commission_repository = CommissionRepository(db)
    account_block_repository = AccountBlockRepository(db)

    block_service = BlockService(account_block_repository)

    fraud_checker = FraudChecker(
        min_amount=settings.MIN_PAYMENT_AMOUNT,
        max_amount=settings.MAX_PAYMENT_AMOUNT,
        block_service=block_service,
    )

    fraud_context_provider = DatabaseFraudContextProvider(
        payment_repository=payment_repository,
        block_service=block_service,
    )

    fee_calculator = FeeCalculator(
        strategies={
            "electricity": FixedFeeStrategy(
                Decimal("2.50")
            ),
            "water": FixedFeeStrategy(
                Decimal("2.50")
            ),
            "mobile": PercentageFeeStrategy(
                percentage=Decimal("0.015"),
                minimum_fee=Decimal("1.00"),
            ),
            "internet": TieredFeeStrategy(
                threshold=Decimal("200.00"),
                lower_fee=Decimal("2.00"),
                upper_fee=Decimal("4.00"),
            ),
        }
    )

    commission_service = CommissionService(
        commission_repository=commission_repository
    )

    return PaymentService(
        payment_repository=payment_repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_client=wallet_client,
        biller_client=biller_client,
        fraud_context_provider=fraud_context_provider,
        service_repository=service_repository,
        promotion_repository=promotion_repository,
        commission_service=commission_service,
    )
