"""Mock notification providers for local development and testing."""

from typing import Protocol


class NotificationProvider(Protocol):
    async def send(self, recipient: str, message: str) -> bool: ...


class MockProvider:
    async def send(self, recipient: str, message: str) -> bool:
        return True


class MockEmailProvider(MockProvider):
    pass


class MockSMSProvider(MockProvider):
    pass


class MockPushProvider(MockProvider):
    pass
