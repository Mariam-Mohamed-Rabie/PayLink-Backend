
import asyncio
from decimal import Decimal
from uuid import uuid4

from paylink.notifications.events import EventBus, PaymentEvent
from paylink.notifications.providers import MockEmailProvider
from paylink.notifications.service import NotificationService
from paylink.reconciliation.service import reconcile


def test_notification_sent():
    async def run():
        service = NotificationService({"email": MockEmailProvider()})
        result = await service.notify("email", "test@example.com", "Hello")

        assert result.status == "sent"
        assert result.attempts == 1

    asyncio.run(run())


def test_event_bus_ignores_duplicate_events():
    async def run():
        bus = EventBus()
        received = []

        async def handler(event):
            received.append(event)

        bus.subscribe(handler)

        event = PaymentEvent(
            event_id="event-1",
            payment_ref=uuid4(),
            customer_id=1,
            amount=Decimal("100"),
            status="success",
        )

        await bus.publish(event)
        await bus.publish(event)

        assert len(received) == 1

    asyncio.run(run())


def test_reconciliation():
    id1 = uuid4()
    id2 = uuid4()
    id3 = uuid4()

    payments = [
        {"payment_ref": id1, "amount": "100"},
        {"payment_ref": id2, "amount": "200"},
    ]

    csv_content = (
        "payment_ref,amount\n"
        f"{id1},100\n"
        f"{id2},250\n"
        f"{id3},300\n"
    )

    results = reconcile(payments, csv_content)
    statuses = {result.payment_ref: result.status for result in results}

    assert statuses[id1] == "matched"
    assert statuses[id2] == "amount_mismatch"
    assert statuses[id3] == "unknown_payment"

def test_reconciliation_payment_status_cases():
    from uuid import uuid4

    from paylink.reconciliation.service import reconcile

    failed_ref = uuid4()
    unknown_listed_ref = uuid4()
    unknown_missing_ref = uuid4()

    payments = [
        {"payment_ref": failed_ref, "amount": "100", "status": "Failed"},
        {"payment_ref": unknown_listed_ref, "amount": "200", "status": "Unknown"},
        {"payment_ref": unknown_missing_ref, "amount": "300", "status": "Unknown"},
    ]

    csv_content = (
        "payment_ref,amount\n"
        f"{failed_ref},100\n"
        f"{unknown_listed_ref},200\n"
    )

    results = reconcile(payments, csv_content)
    statuses = {result.payment_ref: result.status for result in results}

    assert statuses[failed_ref] == "failed_payment_in_settlement"
    assert statuses[unknown_listed_ref] == "unknown_payment_settled"
    assert statuses[unknown_missing_ref] == "unknown_payment_missing"
