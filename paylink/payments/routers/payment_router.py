
from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import get_current_user
from paylink.accounts.domain import Role, User
from paylink.db import get_session
from paylink.payments.dependencies import get_payment_service
from paylink.payments.models.payment import Payment
from paylink.payments.repositories.payment_repository import (
    PaymentRepository,
)
from paylink.payments.schemas.payment_schema import (
    PaymentCreate,
    PaymentResponse,
    PaymentStatusResponse,
)
from paylink.payments.services.payment_service import PaymentService
from paylink.payments.services.payment_state_manager import PaymentStatus

router = APIRouter(
    prefix="/api/v1/payments",
    tags=["Payments"],
)


def _can_access_payment(user: User, payment: Payment) -> bool:
    if user.role in (Role.ADMIN, Role.SUPPORT):
        return True

    if user.role == Role.CUSTOMER:
        return payment.customer_id == user.id

    if user.role == Role.AGENT:
        return payment.agent_id == user.id

    return False


@router.post(
    "",
    response_model=PaymentResponse,
    status_code=201,
)
async def create_payment(
    payment_data: PaymentCreate,
    session: AsyncSession = Depends(get_session),
    payment_service: PaymentService = Depends(get_payment_service),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == Role.CUSTOMER:
        customer_id = current_user.id
        agent_id = None

    elif current_user.role == Role.AGENT:
        if payment_data.customer_id is None:
            raise HTTPException(
                status_code=400,
                detail="Agent must provide the customer ID.",
            )

        customer_id = payment_data.customer_id
        agent_id = current_user.id

    else:
        raise HTTPException(
            status_code=403,
            detail="Only customers and agents can create payments.",
        )

    payment = Payment(
        customer_id=customer_id,
        agent_id=agent_id,
        service_id=payment_data.service_id,
        payment_reference=str(uuid4()),
        idempotency_key=payment_data.idempotency_key,
        amount=Decimal(str(payment_data.amount)),
        fee=Decimal("0.00"),
        total_amount=Decimal("0.00"),
        status=PaymentStatus.INITIATED.value,
        failure_reason=None,
        retry_count=0,
    )

    try:
        result = await payment_service.create_payment(
            payment=payment,
            input_data=payment_data.input_data,
        )

        await session.commit()
        await session.refresh(result)
        return result

    except ValueError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception:
        await session.rollback()
        raise


@router.get(
    "/{payment_reference}/status",
    response_model=PaymentStatusResponse,
)
async def get_payment_status(
    payment_reference: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    payment_repository = PaymentRepository(session)

    payment = await payment_repository.get_by_reference(
        payment_reference
    )

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found.",
        )

    if not _can_access_payment(current_user, payment):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to access this payment.",
        )

    return payment


@router.get(
    "/{payment_reference}",
    response_model=PaymentResponse,
)
async def get_payment(
    payment_reference: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    payment_repository = PaymentRepository(session)

    payment = await payment_repository.get_by_reference(
        payment_reference
    )

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found.",
        )

    if not _can_access_payment(current_user, payment):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to access this payment.",
        )

    return payment
