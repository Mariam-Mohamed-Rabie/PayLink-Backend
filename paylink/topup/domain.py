"""Top-up domain: pure Python, no I/O."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class TopupMethod(StrEnum):
    CARD = "card"
    AGENT_CASH = "agent_cash"


class TopupStatus(StrEnum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class TopupError(Exception):
    """Base class for topup errors."""


class InvalidCardNumber(TopupError): ...
class InvalidTopupAmount(TopupError): ...
class InvalidTopupState(TopupError): ...
class TopupNotFound(TopupError): ...
class CustomerNotFound(TopupError): ...
class Forbidden(TopupError): ...


# --- card helpers ----------------------------------------------------------

def validate_card_number(card_number: object) -> str:
    """Return digits-only form, or raise InvalidCardNumber."""
    if not isinstance(card_number, str):
        raise InvalidCardNumber("card_number must be a string")
    digits = card_number.replace(" ", "").replace("-", "")
    if not digits.isdigit():
        raise InvalidCardNumber("card_number must contain digits only")
    if not (13 <= len(digits) <= 19):
        raise InvalidCardNumber(
            f"card_number must be 13-19 digits, got {len(digits)}"
        )
    return digits


def last4(card_number: object) -> str:
    return validate_card_number(card_number)[-4:]


# --- aggregate -------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class TopupRequest:
    id: int | None
    wallet_id: int
    customer_id: int
    method: TopupMethod
    amount: Decimal
    card_last4: str | None
    agent_id: int | None
    status: TopupStatus
    ledger_entry_id: int | None
    failure_reason: str | None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "method", TopupMethod(self.method))
        object.__setattr__(self, "status", TopupStatus(self.status))

        if not isinstance(self.amount, Decimal) or not self.amount.is_finite():
            raise InvalidTopupAmount("amount must be a finite Decimal")
        if self.amount <= 0:
            raise InvalidTopupAmount("amount must be > 0")

        if self.method is TopupMethod.CARD:
            if self.card_last4 is None or self.agent_id is not None:
                raise InvalidTopupState(
                    "card method requires card_last4 and no agent_id"
                )
        else:  # AGENT_CASH
            if self.agent_id is None or self.card_last4 is not None:
                raise InvalidTopupState(
                    "agent_cash requires agent_id and no card_last4"
                )
            if self.agent_id == self.customer_id:
                raise InvalidTopupState("agent_id must differ from customer_id")

        if self.card_last4 is not None:
            if not (isinstance(self.card_last4, str) and len(self.card_last4) == 4
                    and self.card_last4.isdigit()):
                raise InvalidTopupState("card_last4 must be exactly 4 digits")

        if self.status is TopupStatus.SUCCESS and self.ledger_entry_id is None:
            raise InvalidTopupState("success requires ledger_entry_id")
        if self.status is not TopupStatus.SUCCESS and self.ledger_entry_id is not None:
            raise InvalidTopupState("only success may have ledger_entry_id")
        if self.status is TopupStatus.FAILED and not self.failure_reason:
            raise InvalidTopupState("failed requires failure_reason")
