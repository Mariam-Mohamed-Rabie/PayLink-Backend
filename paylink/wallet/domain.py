"""Wallet domain: pure Python, no I/O.

Balances are never stored. They are derived by summing ledger entries per
bucket. Every operation validates first, and only on success appends its new
entries to the wallet and returns them.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import StrEnum
from uuid import UUID

_ZERO = Decimal("0.00")
_CENT = Decimal("0.01")


# --- enums -----------------------------------------------------------------

class Bucket(StrEnum):
    AVAILABLE = "available"
    HELD = "held"


class EntryType(StrEnum):
    TOPUP = "topup"
    HOLD = "hold"
    RELEASE = "release"
    CHARGE = "charge"
    REFUND = "refund"
    COMMISSION = "commission"


# --- errors ----------------------------------------------------------------

class WalletError(Exception):
    """Base class for all wallet domain errors."""


class InvalidAmount(WalletError):
    """Not a finite, positive Decimal with at most 2 decimal places."""


class MissingPaymentRef(WalletError):
    """The operation requires a payment_ref and none was given."""


class InsufficientFunds(WalletError):
    """available_balance is lower than the amount to hold."""


class HoldNotFound(WalletError):
    """No open hold for that payment_ref (never held, or already settled)."""


class InsufficientHeld(WalletError):
    """Amount is greater than the open hold for that payment_ref."""


class HoldAmountMismatch(WalletError):
    """Amount is smaller than the open hold: partial settlement is not allowed."""


class DuplicateOperation(WalletError):
    """The same (wallet, payment_ref, entry_type) was already recorded.

    Raised by the service layer when the database's idempotency constraint
    rejects a second hold / release / charge / refund / commission.
    """


# --- value object ----------------------------------------------------------

@dataclass(frozen=True, slots=True)
class LedgerEntry:
    bucket: Bucket
    signed_amount: Decimal
    entry_type: EntryType
    payment_ref: UUID | None
    created_at: datetime
    id: int | None = None  # set only for entries loaded from the database


def _entry(
    bucket: Bucket,
    signed_amount: Decimal,
    entry_type: EntryType,
    payment_ref: UUID | None,
) -> LedgerEntry:
    return LedgerEntry(
        bucket=bucket,
        signed_amount=signed_amount,
        entry_type=entry_type,
        payment_ref=payment_ref,
        created_at=datetime.now(timezone.utc),
    )


# --- validation ------------------------------------------------------------

def _valid_amount(amount: object) -> Decimal:
    """Return amount quantized to 2 places, or raise InvalidAmount.

    Order matters: type, then finiteness (NaN cannot be ordered), then sign,
    then precision.
    """
    if not isinstance(amount, Decimal):  # rejects float, int, str, bool
        raise InvalidAmount(f"amount must be a Decimal, got {type(amount).__name__}")
    if not amount.is_finite():
        raise InvalidAmount(f"amount must be finite, got {amount}")
    if amount <= 0:
        raise InvalidAmount(f"amount must be greater than zero, got {amount}")
    try:
        quantized = amount.quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        raise InvalidAmount(f"amount is too large to represent: {amount}") from None
    if quantized != amount:
        raise InvalidAmount(f"amount has more than 2 decimal places: {amount}")
    return quantized


def validate_amount(amount: object) -> Decimal:
    """Public alias for _valid_amount, used by other modules (topup, payment)."""
    return _valid_amount(amount)


def _require_payment_ref(payment_ref: UUID | None) -> UUID:
    if payment_ref is None:
        raise MissingPaymentRef("payment_ref is required")
    return payment_ref


# --- aggregate -------------------------------------------------------------

class Wallet:
    def __init__(self, wallet_id: int, entries: Iterable[LedgerEntry] = ()) -> None:
        self.wallet_id = wallet_id
        self._entries: list[LedgerEntry] = list(entries)

    # -- read side --

    @property
    def entries(self) -> tuple[LedgerEntry, ...]:
        return tuple(self._entries)

    @property
    def available_balance(self) -> Decimal:
        return self._balance(Bucket.AVAILABLE)

    @property
    def held_balance(self) -> Decimal:
        return self._balance(Bucket.HELD)

    def _balance(self, bucket: Bucket) -> Decimal:
        return sum(
            (e.signed_amount for e in self._entries if e.bucket == bucket), _ZERO
        )

    def _open_hold(self, payment_ref: UUID) -> Decimal:
        """Amount still held for this payment_ref (hold minus release/charge)."""
        return sum(
            (
                e.signed_amount
                for e in self._entries
                if e.bucket == Bucket.HELD and e.payment_ref == payment_ref
            ),
            _ZERO,
        )

    # -- write side --

    def _record(self, *entries: LedgerEntry) -> list[LedgerEntry]:
        self._entries.extend(entries)
        return list(entries)

    def topup(self, amount: Decimal) -> list[LedgerEntry]:
        amount = _valid_amount(amount)
        return self._record(_entry(Bucket.AVAILABLE, amount, EntryType.TOPUP, None))

    def hold(self, amount: Decimal, payment_ref: UUID | None) -> list[LedgerEntry]:
        amount = _valid_amount(amount)
        payment_ref = _require_payment_ref(payment_ref)
        if amount > self.available_balance:
            raise InsufficientFunds(
                f"cannot hold {amount}: available balance is {self.available_balance}"
            )
        return self._record(
            _entry(Bucket.AVAILABLE, -amount, EntryType.HOLD, payment_ref),
            _entry(Bucket.HELD, amount, EntryType.HOLD, payment_ref),
        )

    def release(self, amount: Decimal, payment_ref: UUID | None) -> list[LedgerEntry]:
        amount, payment_ref = self._validated_settlement(amount, payment_ref)
        return self._record(
            _entry(Bucket.HELD, -amount, EntryType.RELEASE, payment_ref),
            _entry(Bucket.AVAILABLE, amount, EntryType.RELEASE, payment_ref),
        )

    def charge(self, amount: Decimal, payment_ref: UUID | None) -> list[LedgerEntry]:
        amount, payment_ref = self._validated_settlement(amount, payment_ref)
        return self._record(
            _entry(Bucket.HELD, -amount, EntryType.CHARGE, payment_ref),
        )

    def refund(self, amount: Decimal, payment_ref: UUID | None) -> list[LedgerEntry]:
        return self._credit(EntryType.REFUND, amount, payment_ref)

    def commission(
        self, amount: Decimal, payment_ref: UUID | None
    ) -> list[LedgerEntry]:
        return self._credit(EntryType.COMMISSION, amount, payment_ref)

    # -- helpers --

    def _credit(
        self, entry_type: EntryType, amount: Decimal, payment_ref: UUID | None
    ) -> list[LedgerEntry]:
        amount = _valid_amount(amount)
        payment_ref = _require_payment_ref(payment_ref)
        return self._record(_entry(Bucket.AVAILABLE, amount, entry_type, payment_ref))

    def _validated_settlement(
        self, amount: Decimal, payment_ref: UUID | None
    ) -> tuple[Decimal, UUID]:
        """Validate a release/charge: a hold is settled once, in full."""
        amount = _valid_amount(amount)
        payment_ref = _require_payment_ref(payment_ref)
        open_hold = self._open_hold(payment_ref)
        if open_hold <= 0:
            raise HoldNotFound(f"no open hold for payment_ref {payment_ref}")
        if amount > open_hold:
            raise InsufficientHeld(
                f"amount {amount} exceeds the open hold {open_hold}"
            )
        if amount < open_hold:
            raise HoldAmountMismatch(
                f"amount {amount} is less than the open hold {open_hold}; "
                "a hold must be settled in full"
            )
        return amount, payment_ref
