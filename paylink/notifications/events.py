"""Payment event contract and lightweight in-process event bus."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Awaitable, Callable
from uuid import UUID


@dataclass(frozen=True)
class PaymentEvent:
    event_id: str
    payment_ref: UUID
    customer_id: int
    amount: Decimal
    status: str
    event_type: str = "payment.updated"


EventHandler = Callable[[PaymentEvent], Awaitable[None]]


class EventBus:
    def __init__(self):
        self._handlers: list[EventHandler] = []
        self._processed: set[str] = set()

    def subscribe(self, handler: EventHandler) -> None:
        self._handlers.append(handler)

    async def publish(self, event: PaymentEvent) -> None:
        if event.event_id in self._processed:
            return

        for handler in self._handlers:
            await handler(event)

        self._processed.add(event.event_id)
