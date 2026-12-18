"""Wallet service: balances, history, and the money operations other modules use.

Operations (hold / release / charge / commission) each run in ONE database
transaction: lock the wallet row, rebuild the aggregate, let the domain
validate and produce ledger entries, insert them. The audit_log rows are
written by a database trigger in the same transaction.

Transaction handling: if the caller already opened a transaction on the
session (for example the payment module updating its own tables in the same
unit of work), the operation runs inside a SAVEPOINT and the caller commits.
Otherwise it opens and commits its own transaction.
"""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.domain import Role
from paylink.wallet.domain import DuplicateOperation, LedgerEntry
from paylink.wallet.repository import WalletNotFound, WalletRepository


@dataclass(frozen=True, slots=True)
class WalletSummary:
    wallet_id: int
    currency: str
    available_balance: Decimal
    held_balance: Decimal


class WalletService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = WalletRepository(session)

    # -- read side --

    async def get_wallet_id(self, user_id: int) -> int:
        wallet_id = await self._repo.get_wallet_id_for_user(user_id)
        if wallet_id is None:
            raise WalletNotFound(f"no wallet for user {user_id}")
        return wallet_id

    async def get_summary(self, wallet_id: int) -> WalletSummary:
        currency, available, held = await self._repo.get_summary(wallet_id)
        return WalletSummary(wallet_id, currency, available, held)

    async def get_summary_for_user(self, user_id: int) -> WalletSummary:
        return await self.get_summary(await self.get_wallet_id(user_id))

    async def history(
        self, wallet_id: int, *, limit: int = 50, offset: int = 0
    ) -> list[LedgerEntry]:
        return await self._repo.history(wallet_id, limit=limit, offset=offset)

    async def history_for_user(
        self, user_id: int, *, limit: int = 50, offset: int = 0
    ) -> list[LedgerEntry]:
        return await self.history(
            await self.get_wallet_id(user_id), limit=limit, offset=offset
        )

    # -- money operations (used by the payment module) --

    async def hold(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID,
        actor_id: int | None = None, actor_role: Role | None = None,
    ) -> list[LedgerEntry]:
        """available -> held. Raises InsufficientFunds."""
        return await self._apply("hold", wallet_id, amount, payment_ref, actor_id, actor_role)

    async def release(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID,
        actor_id: int | None = None, actor_role: Role | None = None,
    ) -> list[LedgerEntry]:
        """held -> available (payment failed). Must equal the open hold."""
        return await self._apply("release", wallet_id, amount, payment_ref, actor_id, actor_role)

    async def charge(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID,
        actor_id: int | None = None, actor_role: Role | None = None,
    ) -> list[LedgerEntry]:
        """held -> spent (payment completed). Must equal the open hold."""
        return await self._apply("charge", wallet_id, amount, payment_ref, actor_id, actor_role)

    async def credit_commission(
        self, *, wallet_id: int, amount: Decimal, payment_ref: UUID,
        actor_id: int | None = None, actor_role: Role | None = None,
    ) -> list[LedgerEntry]:
        """Credit an agent's wallet with their commission."""
        return await self._apply("commission", wallet_id, amount, payment_ref, actor_id, actor_role)

    # -- internals --

    def _transaction(self) -> AbstractAsyncContextManager:
        if self._session.in_transaction():
            return self._session.begin_nested()  # caller owns the outer commit
        return self._session.begin()

    async def _apply(
        self,
        operation: str,
        wallet_id: int,
        amount: Decimal,
        payment_ref: UUID,
        actor_id: int | None,
        actor_role: Role | None,
    ) -> list[LedgerEntry]:
        try:
            async with self._transaction():
                if actor_id is not None and actor_role is not None:
                    await self._set_actor(actor_id, actor_role)
                wallet = await self._repo.load_for_update(wallet_id)
                entries = getattr(wallet, operation)(amount, payment_ref)
                await self._repo.save(wallet_id, entries)
                return entries
        except IntegrityError as e:
            if "uq_ledger_idempotency" in str(e.orig):
                raise DuplicateOperation(
                    f"{operation} already recorded for payment {payment_ref}"
                ) from e
            raise

    async def _set_actor(self, actor_id: int, role: Role) -> None:
        await self._session.execute(
            text(
                "SELECT set_config('app.actor_user_id', :uid, true), "
                "set_config('app.actor_role', :role, true)"
            ),
            {"uid": str(actor_id), "role": role.value},
        )
