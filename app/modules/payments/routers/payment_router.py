
from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_payment_service
from app.modules.payments.models.payment import Payment
from app.modules.payments.repositories.payment_repository import (
    PaymentRepository,
)
from app.modules.payments.schemas.payment_schema import (
    PaymentCreate,
    PaymentResponse,
    PaymentStatusResponse,
)
from app.modules.payments.services.payment_service import PaymentService
from app.modules.payments.services.payment_state_manager import PaymentStatus

router = APIRouter(
    prefix="/api/v1/payments",
    tags=["Payments"],
)


@router.post(
    "",
    response_model=PaymentResponse,
    status_code=201,
)
def create_payment(
    payment_data: PaymentCreate,
    db: Session = Depends(get_db),
    payment_service: PaymentService = Depends(get_payment_service),
):
    payment = Payment(
        customer_id=payment_data.customer_id,
        agent_id=payment_data.agent_id,
        service_id=payment_data.service_id,
        payment_reference=str(uuid4()),
        idempotency_key=payment_data.idempotency_key,
        amount=payment_data.amount,
        fee=Decimal("0.00"),
        total_amount=Decimal("0.00"),
        status=PaymentStatus.INITIATED.value,
        failure_reason=None,
        retry_count=0,
    )

    try:
        result = payment_service.create_payment(
            payment=payment,
            input_data=payment_data.input_data,
        )

        db.commit()
        db.refresh(result)

        return result

    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception:
        db.rollback()
        raise


@router.get(
    "/{payment_reference}/status",
    response_model=PaymentStatusResponse,
)
def get_payment_status(
    payment_reference: str,
    db: Session = Depends(get_db),
):
    payment_repository = PaymentRepository(db)

    payment = payment_repository.get_by_reference(
        payment_reference
    )

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found.",
        )

    return payment


@router.get(
    "/{payment_reference}",
    response_model=PaymentResponse,
)
def get_payment(
    payment_reference: str,
    db: Session = Depends(get_db),
):
    payment_repository = PaymentRepository(db)

    payment = payment_repository.get_by_reference(
        payment_reference
    )

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found.",
        )

    return payment
