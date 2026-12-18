
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class WalletOperationResult:
    success: bool
    operation_reference: str | None = None
    failure_reason: str | None = None


class WalletClient(Protocol):

    def hold_funds(
        self,
        customer_id: int,
        amount: Decimal,
        payment_reference: str,
    ) -> WalletOperationResult:
        """
        Hold funds for a payment.

        May raise IntegrationError if the operation definitely did not execute.
        May raise IntegrationOutcomeUnknownError if the hold may have executed
        but its outcome could not be confirmed.
        """

    def release_hold(
        self,
        customer_id: int,
        payment_reference: str,
    ) -> WalletOperationResult:
        """
        Release a previously held payment amount.

        May raise IntegrationError if the release definitely did not execute.
        May raise IntegrationOutcomeUnknownError if the release may have
        executed but its outcome could not be confirmed.
        """
