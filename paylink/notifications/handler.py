
"""Background handler for payment events and customer notifications."""

import json
from uuid import UUID

from sqlalchemy import text


def build_notification_handler(session_factory, notification_service):
    async def handle(event):
        await _process_event(event, session_factory, notification_service)

    return handle


async def _process_event(event, session_factory, notification_service):
    event_id = event.event_id
    payment_ref = UUID(str(
        getattr(event, "payment_reference", getattr(event, "payment_ref", ""))
    ))
    customer_id = event.customer_id
    amount = event.amount
    status_value = getattr(event.status, "value", event.status)
    status = str(status_value).lower()

    if status not in {"completed", "failed", "unknown"}:
        raise ValueError(f"Unsupported payment status: {status}")

    messages = {
        "completed": "Your payment was completed successfully.",
        "failed": "Your payment failed. Please check your payment details.",
        "unknown": "Your payment is still being processed. Please wait.",
    }

    async with session_factory() as session:
        # Persist the event once. Duplicate event IDs are ignored.
        result = await session.execute(
            text("""
                INSERT INTO payment_events (
                    event_id, payment_ref, customer_id,
                    amount, status, payload
                )
                VALUES (
                    :event_id, :payment_ref, :customer_id,
                    :amount, :status, CAST(:payload AS jsonb)
                )
                ON CONFLICT (event_id) DO NOTHING
                RETURNING event_id
            """),
            {
                "event_id": event_id,
                "payment_ref": payment_ref,
                "customer_id": customer_id,
                "amount": amount,
                "status": status,
                "payload": json.dumps({
                    "payment_ref": str(payment_ref),
                    "customer_id": customer_id,
                    "amount": str(amount),
                    "status": status,
                }),
            },
        )

        event_inserted = result.scalar_one_or_none() is not None
        await session.commit()

        if not event_inserted:
            existing_result = await session.execute(
                text("""
                    SELECT processed_at
                    FROM payment_events
                    WHERE event_id = :event_id
                """),
                {"event_id": event_id},
            )

            existing_event = existing_result.mappings().first()

            if existing_event is None or existing_event["processed_at"] is not None:
                return

        customer_result = await session.execute(
            text("SELECT phone, email FROM users WHERE id = :customer_id"),
            {"customer_id": customer_id},
        )
        customer = customer_result.mappings().first()

        if customer is None:
            raise ValueError(f"Customer {customer_id} was not found")

        recipients = [
            ("sms", customer["phone"]),
            # Mock recipient until a real push-token source is available.
            ("push", str(customer_id)),
        ]

        if customer["email"]:
            recipients.append(("email", customer["email"]))

        for channel, recipient in recipients:
            insert_result = await session.execute(
                text("""
                    INSERT INTO notifications (
                        customer_id, payment_ref, channel,
                        recipient, message, status, attempts, max_attempts
                    )
                    SELECT
                        :customer_id, :payment_ref, :channel,
                        :recipient, :message, 'pending', 0, 4
                    WHERE NOT EXISTS (
                        SELECT 1
                        FROM notifications
                        WHERE customer_id = :customer_id
                        AND payment_ref = :payment_ref
                        AND channel = :channel
                    )
                    RETURNING id
                """),
                {
                    "customer_id": customer_id,
                    "payment_ref": payment_ref,
                    "channel": channel,
                    "recipient": recipient,
                    "message": messages[status],
                },
            )
            notification_id = insert_result.scalar_one_or_none()

            if notification_id is None:
                continue

            await session.commit()

            delivery = await notification_service.notify(
                channel, recipient, messages[status]
            )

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
                            notification_id, attempt_number,
                            success, provider_response, error_message
                        )
                        VALUES (
                            :notification_id, :attempt_number,
                            :success, :provider_response, :error_message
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

        await session.execute(
            text("""
                UPDATE payment_events
                SET processed_at = now()
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        )
        await session.commit()
