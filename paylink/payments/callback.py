"""Applies a biller callback result (TopUpNet) to the waiting payment."""

from __future__ import annotations

from paylink.db import get_session
from paylink.integrations.schemas.biller_schemas import PaymentResult
from paylink.payments.dependencies import get_payment_service


async def apply_biller_callback(result: PaymentResult) -> None:
    """Handler registered with paylink.integrations.api.set_payment_result_handler."""
    async for session in get_session():
        service = await get_payment_service(session)
        applied = await service.apply_biller_result(result)
        await session.commit()
        if not applied:
            # Unknown reference, already finished, or a duplicate callback: ignored on purpose.
            return
