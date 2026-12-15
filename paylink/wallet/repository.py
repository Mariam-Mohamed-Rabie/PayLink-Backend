"""Async persistence for the Wallet aggregate.

The repository never commits: the caller owns the transaction. That matters
because the database checks hold/release pairs at COMMIT (deferred constraint
trigger) and writes the audit_log rows in the same transaction as the entries.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import insert, select, text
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

    # -- read-only queries (no aggregate, no lock) --

    async def get_wallet_id_for_user(self, user_id: int) -> int | None:
        result = await self._session.execute(
            select(WalletModel.id).where(WalletModel.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_summary(self, wallet_id: int) -> tuple[str, Decimal, Decimal]:
        """Return (currency, available, held) from the v_wallet_balances view."""
        row = (
            await self._session.execute(
                text(
                    "SELECT w.currency, b.available_balance, b.held_balance "
                    "FROM wallets w JOIN v_wallet_balances b ON b.wallet_id = w.id "
                    "WHERE w.id = :wid"
                ),
                {"wid": wallet_id},
            )
        ).one_or_none()
        if row is None:
            raise WalletNotFound(f"wallet {wallet_id} does not exist")
        return row[0], row[1], row[2]

    async def history(
        self, wallet_id: int, *, limit: int = 50, offset: int = 0
    ) -> list[LedgerEntry]:
        """Ledger entries, newest first."""
        rows = (
            await self._session.execute(
                select(LedgerEntryModel)
                .where(LedgerEntryModel.wallet_id == wallet_id)
                .order_by(LedgerEntryModel.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).scalars()
        return [self._to_entry(r) for r in rows]

    # -- internals --

    @staticmethod
    def _to_entry(row: LedgerEntryModel) -> LedgerEntry:
        return LedgerEntry(
            bucket=Bucket(row.bucket),
            signed_amount=row.signed_amount,
            entry_type=EntryType(row.entry_type),
            payment_ref=row.payment_ref,
            created_at=row.created_at,
            id=row.id,
        )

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
        entries = [self._to_entry(row) for row in rows]
        return Wallet(wallet_id=wallet_id, entries=entries)
