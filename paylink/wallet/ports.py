"""Wallet port: the contract the payment module codes against.

WalletService (paylink.wallet.service) is the real implementation. A mock
wallet only has to implement these five methods. Every money method is
keyed by ``payment_ref`` and is idempotent at the database level: calling it
twice for the same payment raises DuplicateOperation instead of moving
money twice.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol
from uuid import UUID

from paylink.wallet.domain import LedgerEntry
from paylink.wallet.service import WalletSummary


class WalletPort(Protocol):
    async def get_summary(self, wallet_id: int) -> WalletSummary: ...

    async def hold(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID
    ) -> list[LedgerEntry]: ...

    async def release(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID
    ) -> list[LedgerEntry]: ...

    async def charge(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID
    ) -> list[LedgerEntry]: ...

    async def credit_commission(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID
    ) -> list[LedgerEntry]: ...
