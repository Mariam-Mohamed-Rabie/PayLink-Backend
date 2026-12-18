
from decimal import Decimal

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.biller.repository import BillerCatalogRepository
from paylink.db import get_session
from paylink.integrations.registry import get_adapter
from paylink.payments.repositories.account_block_repository import (
    AccountBlockRepository,
)
from paylink.payments.repositories.commission_repository import (
    CommissionRepository,
)
from paylink.payments.repositories.payment_repository import (
    PaymentRepository,
)
from paylink.payments.repositories.promotion_repository import (
    PromotionRepository,
)
from paylink.payments.services.block_service import BlockService
from paylink.payments.services.commission_service import CommissionService
from paylink.payments.services.fee_calculator import (
    FeeCalculator,
    FixedFeeStrategy,
    PercentageFeeStrategy,
    TieredFeeStrategy,
)
from paylink.payments.services.fraud_checker import FraudChecker
from paylink.payments.services.fraud_context_provider import (
    DatabaseFraudContextProvider,
)
from paylink.payments.services.payment_service import PaymentService
from paylink.wallet.service import WalletService


async def get_payment_service(
    session: AsyncSession = Depends(get_session),
) -> PaymentService:
    payment_repository = PaymentRepository(session)

    account_block_repository = AccountBlockRepository(session)
    block_service = BlockService(account_block_repository)

    fraud_context_provider = DatabaseFraudContextProvider(
        payment_repository=payment_repository,
        block_service=block_service,
    )

    # Service-specific amount limits are validated by BillerCatalogRepository.
    fraud_checker = FraudChecker(
        block_service=block_service,
    )

    fee_calculator = FeeCalculator(
        strategies={
            "electricity": FixedFeeStrategy(Decimal("2.50")),
            "water": FixedFeeStrategy(Decimal("2.50")),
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

    wallet_service = WalletService(session)
    biller_catalog_repository = BillerCatalogRepository(session)
    promotion_repository = PromotionRepository(session)

    commission_repository = CommissionRepository(session)
    commission_service = CommissionService(commission_repository)

    return PaymentService(
        payment_repository=payment_repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_service=wallet_service,
        fraud_context_provider=fraud_context_provider,
        biller_catalog_repository=biller_catalog_repository,
        promotion_repository=promotion_repository,
        commission_service=commission_service,
        adapter_factory=get_adapter,
    )
