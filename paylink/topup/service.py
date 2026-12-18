"""Top-up service: card and agent-cash flows."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.domain import Role
from paylink.accounts.repository import UserRepository
from paylink.config import Settings
from paylink.topup.domain import (
    CustomerNotFound,
    Forbidden,
    TopupMethod,
    TopupNotFound,
    TopupRequest,
    TopupStatus,
    validate_card_number,
)
from paylink.topup.repository import TopupRepository
from paylink.wallet.domain import validate_amount
from paylink.wallet.repository import WalletNotFound, WalletRepository


class TopupService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = TopupRepository(session)
        self._wallet_repo = WalletRepository(session)
        self._user_repo = UserRepository(session)

    # -- public operations --

    async def card_topup(
        self, *, customer_id: int, card_number: str, amount: Decimal
    ) -> TopupRequest:
        digits = validate_card_number(card_number)
        card_last4 = digits[-4:]
        validate_amount(amount)  # raises InvalidAmount if bad

        # All reads happen INSIDE the transaction block: the AsyncSession
        # autobegins on the first query, and calling session.begin() after
        # that raises "A transaction is already begun".
        async with self._session.begin():
            wallet_id = await self._repo.get_wallet_id_for_user(customer_id)
            if wallet_id is None:
                raise WalletNotFound(f"no wallet for user {customer_id}")

            # Test fail card -> record FAILED, no wallet touch.
            if card_last4 == self._settings.test_fail_card_last4:
                return await self._repo.create_topup_request(
                    wallet_id=wallet_id,
                    customer_id=customer_id,
                    method=TopupMethod.CARD,
                    amount=amount,
                    card_last4=card_last4,
                    agent_id=None,
                    status=TopupStatus.FAILED,
                    failure_reason="test card declined",
                )

            await self._set_actor(customer_id, Role.CUSTOMER)
            wallet = await self._wallet_repo.load_for_update(wallet_id)
            entries = wallet.topup(amount)
            entry_ids = await self._wallet_repo.save(wallet_id, entries)
            return await self._repo.create_topup_request(
                wallet_id=wallet_id,
                customer_id=customer_id,
                method=TopupMethod.CARD,
                amount=amount,
                card_last4=card_last4,
                agent_id=None,
                status=TopupStatus.SUCCESS,
                ledger_entry_id=entry_ids[0],
            )

    async def agent_cash_topup(
        self, *, agent_id: int, customer_phone: str, amount: Decimal
    ) -> TopupRequest:
        validate_amount(amount)  # raises InvalidAmount if bad

        async with self._session.begin():
            agent = await self._user_repo.get_by_id(agent_id)
            if agent is None or agent.role is not Role.AGENT:
                raise Forbidden("only an agent may perform agent-cash top-ups")

            customer = await self._user_repo.get_by_phone(customer_phone)
            if customer is None or customer.role is not Role.CUSTOMER:
                raise CustomerNotFound(f"no customer with phone {customer_phone}")

            wallet_id = await self._repo.get_wallet_id_for_user(customer.id)
            if wallet_id is None:
                raise WalletNotFound(f"no wallet for user {customer.id}")

            await self._set_actor(agent_id, Role.AGENT)
            wallet = await self._wallet_repo.load_for_update(wallet_id)
            entries = wallet.topup(amount)
            entry_ids = await self._wallet_repo.save(wallet_id, entries)
            return await self._repo.create_topup_request(
                wallet_id=wallet_id,
                customer_id=customer.id,
                method=TopupMethod.AGENT_CASH,
                amount=amount,
                card_last4=None,
                agent_id=agent_id,
                status=TopupStatus.SUCCESS,
                ledger_entry_id=entry_ids[0],
            )

    async def get_topup(
        self, *, topup_id: int, requesting_user_id: int
    ) -> TopupRequest:
        req = await self._repo.get_by_id(topup_id)
        if req is None:
            raise TopupNotFound(f"topup {topup_id} not found")
        if requesting_user_id not in (req.customer_id, req.agent_id):
            raise Forbidden("not your topup")
        return req

    async def list_mine(
        self, *, user_id: int, limit: int = 50
    ) -> list[TopupRequest]:
        return await self._repo.list_for_user(user_id, limit=limit)

    # -- internals --

    async def _set_actor(self, actor_id: int, role: Role) -> None:
        await self._session.execute(
            text(
                "SELECT set_config('app.actor_user_id', :uid, true), "
                "set_config('app.actor_role', :role, true)"
            ),
            {"uid": str(actor_id), "role": role.value},
        )
