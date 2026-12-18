
"""Notification dispatch with retry tracking."""

from dataclasses import dataclass, field


@dataclass
class NotificationAttempt:
    attempt_number: int
    success: bool
    provider_response: str | None = None
    error_message: str | None = None


@dataclass
class NotificationResult:
    channel: str
    recipient: str
    status: str
    attempts: int
    attempt_history: list[NotificationAttempt] = field(default_factory=list)


class NotificationService:
    def __init__(self, providers: dict, max_attempts: int = 4):
        self.providers = providers
        self.max_attempts = max_attempts

    async def notify(
        self, channel: str, recipient: str, message: str
    ) -> NotificationResult:
        provider = self.providers.get(channel)
        if provider is None:
            raise ValueError(f"Unsupported notification channel: {channel}")

        history = []

        for attempt in range(1, self.max_attempts + 1):
            try:
                success = await provider.send(recipient, message)

                history.append(
                    NotificationAttempt(
                        attempt_number=attempt,
                        success=success,
                        provider_response="Success" if success else "Provider returned failure",
                    )
                )

                if success:
                    return NotificationResult(
                        channel, recipient, "sent", attempt, history
                    )

            except Exception as exc:
                history.append(
                    NotificationAttempt(
                        attempt_number=attempt,
                        success=False,
                        error_message=str(exc),
                    )
                )

        return NotificationResult(
            channel, recipient, "undelivered", self.max_attempts, history
        )
