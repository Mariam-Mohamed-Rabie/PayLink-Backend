
from fastapi import APIRouter, Depends, HTTPException

from paylink.accounts.auth import require_role
from paylink.accounts.domain import Role
from paylink.reconciliation.schemas import (
    ReconciliationIn,
    ReconciliationResultOut,
)
from paylink.reconciliation.service import reconcile

router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])

_reconciliation_access = require_role(Role.ADMIN, Role.SUPPORT)


@router.post(
    "/compare",
    response_model=list[ReconciliationResultOut],
)
async def compare_settlement(
    payload: ReconciliationIn,
    _current=Depends(_reconciliation_access),
):
    try:
        results = reconcile(
            [payment.model_dump() for payment in payload.payments],
            payload.csv_content,
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid settlement data: {exc}",
        ) from exc

    return [
        ReconciliationResultOut(
            payment_ref=result.payment_ref,
            status=result.status,
            expected_amount=result.expected_amount,
            settlement_amount=result.settlement_amount,
        )
        for result in results
    ]
