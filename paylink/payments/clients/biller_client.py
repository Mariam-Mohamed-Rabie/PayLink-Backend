
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Protocol


class BillerPaymentStatus(str, Enum):
    CONFIRMED = "Confirmed"
    REJECTED = "Rejected"
    PENDING = "Pending"
    TIMEOUT = "Timeout"


@dataclass(frozen=True)
class BillerPaymentRequest:
    payment_reference: str
    service_id: int
    amount: Decimal
    input_data: dict[str, str]


@dataclass(frozen=True)
class BillerPaymentResult:
    status: BillerPaymentStatus
    biller_reference: str | None = None
    failure_reason: str | None = None


class BillerClient(Protocol):

    def submit_payment(
        self,
        request: BillerPaymentRequest,
    ) -> BillerPaymentResult:
        """
        Submit a payment to the biller.

        May raise IntegrationError if the request definitely did not execute.
        May raise IntegrationOutcomeUnknownError if the request may have
        reached the biller but its outcome could not be confirmed.
        """

    def query_payment(
        self,
        payment_reference: str,
    ) -> BillerPaymentResult:
        """
        Query the status of a previously submitted payment.

        May raise IntegrationError if the query definitely did not execute.
        May raise IntegrationOutcomeUnknownError if the query outcome
        could not be confirmed.
        """
