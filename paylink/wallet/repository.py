"""Async persistence for the Wallet aggregate.

The repository never commits: the caller owns the transaction. That matters
because the database checks hold/release pairs at COMMIT (deferred constraint
trigger) and writes the audit_log rows in the same transaction as the entries.
"""

from __future__ import annotations

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.wallet.domain import Bucket, EntryType, LedgerEntry, Wallet
from paylink.wallet.models import LedgerEntryModel, WalletModel


class WalletNotFound(Exception):
    """No wallets row with that id."""


class WalletRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def load(self, wallet_id: int) -> Wallet:
        """Build the aggregate from its ledger entries (no lock)."""
        await self._require_wallet(wallet_id, lock=False)
        return await self._build(wallet_id)

    async def load_for_update(self, wallet_id: int) -> Wallet:
        """Lock the wallets row, then build the aggregate.

        The lock is held until the surrounding transaction ends. The entries
        are read AFTER the lock is granted, so a waiting caller sees every
        entry committed by the one it waited for.
        """
        await self._require_wallet(wallet_id, lock=True)
        return await self._build(wallet_id)

    async def save(self, wallet_id: int, new_entries: list[LedgerEntry]) -> list[int]:
        """Insert new ledger entries, in order. Never updates or deletes.

        Returns the generated ledger_entry ids, in the same order as
        ``new_entries``. Callers that don't need the ids can ignore the return.
        """
        if not new_entries:
            return []
        result = await self._session.execute(
            insert(LedgerEntryModel).returning(LedgerEntryModel.id),
            [
                {
                    "wallet_id": wallet_id,
                    "bucket": str(entry.bucket),
                    "signed_amount": entry.signed_amount,
                    "entry_type": str(entry.entry_type),
                    "payment_ref": entry.payment_ref,
                    "created_at": entry.created_at,
                }
                for entry in new_entries
            ],
        )
        return [row[0] for row in result.all()]

    # -- internals --

    async def _require_wallet(self, wallet_id: int, *, lock: bool) -> None:
        statement = select(WalletModel.id).where(WalletModel.id == wallet_id)
        if lock:
            statement = statement.with_for_update()  # SELECT ... FOR UPDATE
        found = (await self._session.execute(statement)).scalar_one_or_none()
        if found is None:
            raise WalletNotFound(f"wallet {wallet_id} does not exist")

    async def _build(self, wallet_id: int) -> Wallet:
        rows = (
            await self._session.execute(
                select(LedgerEntryModel)
                .where(LedgerEntryModel.wallet_id == wallet_id)
                .order_by(LedgerEntryModel.id)
            )
        ).scalars()
        entries = [
            LedgerEntry(
                bucket=Bucket(row.bucket),
                signed_amount=row.signed_amount,
                entry_type=EntryType(row.entry_type),
                payment_ref=row.payment_ref,
                created_at=row.created_at,
            )
            for row in rows
        ]
        return Wallet(wallet_id=wallet_id, entries=entries)
