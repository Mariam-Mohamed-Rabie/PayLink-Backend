
"""Notification API with database persistence and retry tracking."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.auth import require_role
from paylink.accounts.domain import Role
from paylink.db import get_session
from paylink.notifications.providers import (
    MockEmailProvider,
    MockSMSProvider,
    MockPushProvider,
)
from paylink.notifications.schemas import (
    NotificationCreate,
    NotificationResponse,
)
from paylink.notifications.service import NotificationService


router = APIRouter(prefix="/notifications", tags=["notifications"])

notification_service = NotificationService(
    {
        "email": MockEmailProvider(),
        "sms": MockSMSProvider(),
        "push": MockPushProvider(),
    },
    max_attempts=4,
)

notification_access = require_role(Role.ADMIN, Role.SUPPORT)


@router.post("/send", response_model=NotificationResponse)
async def send_notification(
    payload: NotificationCreate,
    _current=Depends(notification_access),
    session: AsyncSession = Depends(get_session),
):
    try:
        # 1. Save the notification before attempting delivery.
        insert_query = text("""
            INSERT INTO notifications (
                customer_id, payment_ref, channel,
                recipient, message, status, attempts, max_attempts
            )
            VALUES (
                :customer_id, :payment_ref, :channel,
                :recipient, :message, 'pending', 0, 4
            )
            RETURNING id
        """)

        result = await session.execute(
            insert_query,
            {
                "customer_id": payload.customer_id,
                "payment_ref": payload.payment_ref,
                "channel": payload.channel,
                "recipient": payload.recipient,
                "message": payload.message,
            },
        )

        notification_id = result.scalar_one()
        await session.commit()

    except Exception as exc:
        await session.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save notification",
        ) from exc

    # 2. Attempt delivery.
    try:
        delivery = await notification_service.notify(
            payload.channel,
            payload.recipient,
            payload.message,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Notification delivery could not be processed",
        ) from exc

    # 3. Save final status and every delivery attempt.
    try:
        await session.execute(
            text("""
                UPDATE notifications
                SET status = :status,
                    attempts = :attempts,
                    last_error = :last_error
                WHERE id = :notification_id
            """),
            {
                "status": delivery.status,
                "attempts": delivery.attempts,
                "last_error": (
                    delivery.attempt_history[-1].error_message
                    if delivery.status == "undelivered"
                    and delivery.attempt_history
                    else None
                ),
                "notification_id": notification_id,
            },
        )

        for attempt in delivery.attempt_history:
            await session.execute(
                text("""
                    INSERT INTO notification_attempts (
                        notification_id,
                        attempt_number,
                        success,
                        provider_response,
                        error_message
                    )
                    VALUES (
                        :notification_id,
                        :attempt_number,
                        :success,
                        :provider_response,
                        :error_message
                    )
                """),
                {
                    "notification_id": notification_id,
                    "attempt_number": attempt.attempt_number,
                    "success": attempt.success,
                    "provider_response": attempt.provider_response,
                    "error_message": attempt.error_message,
                },
            )

        await session.commit()

    except Exception as exc:
        await session.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save notification delivery results",
        ) from exc

    return NotificationResponse(
        id=notification_id,
        channel=delivery.channel,
        recipient=delivery.recipient,
        status=delivery.status,
        attempts=delivery.attempts,
    )
