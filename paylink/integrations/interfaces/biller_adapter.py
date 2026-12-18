"""The contract every biller adapter must follow (Adapter pattern).

Payment Processing codes against BillerAdapter only. It never imports
ElectroCo, AquaCo or TopUpNet code, so adding a biller never touches it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import ClassVar
from uuid import UUID

from paylink.integrations.schemas.biller_schemas import (
    InquiryRequest,
    InquiryResult,
    PaymentRequest,
    PaymentResult,
)


class BillerAdapter(ABC):
    """One adapter per biller. Hides its protocol, format and error codes.

    Rules every implementation follows:
    * Money in and out is Decimal EGP (ElectroCo v2 piasters stay inside).
    * Expected outcomes (refusal, timeout, biller down) are returned in the
      result object, never raised.
    * Each call enforces the biller timeout and never waits longer.
    * A timeout on ``pay`` returns outcome UNKNOWN, never REFUSED.
    """

    # Matches the code in the Biller Catalog, e.g. "electroco".
    biller_code: ClassVar[str]

    @abstractmethod
    async def inquire(self, request: InquiryRequest) -> InquiryResult:
        """Ask what the customer owes (or validate inputs for TopUpNet)."""

    @abstractmethod
    async def pay(self, request: PaymentRequest) -> PaymentResult:
        """Send the payment to the biller."""

    @abstractmethod
    async def query_status(self, payment_ref: UUID) -> PaymentResult:
        """Ask the biller what happened to an earlier payment.

        Used to re-query payments stuck in Unknown (after 1, 5, 15 min).
        """


class CallbackCapableAdapter(BillerAdapter):
    """For billers that report results later by calling PayLink (TopUpNet)."""

    @abstractmethod
    def parse_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> PaymentResult:
        """Check the shared secret and turn a callback into a PaymentResult.

        Raises CallbackAuthError (bad/missing secret) or
        CallbackPayloadError (malformed body). Does no I/O.
        """
