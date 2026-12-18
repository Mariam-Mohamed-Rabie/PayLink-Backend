"""Async persistence for topup_requests."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.topup.domain import (
    TopupMethod,
    TopupRequest,
    TopupStatus,
)
from paylink.topup.models import TopupRequestModel


class TopupRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_topup_request(
        self,
        *,
        wallet_id: int,
        customer_id: int,
        method: TopupMethod,
        amount: Decimal,
        card_last4: str | None,
        agent_id: int | None,
        status: TopupStatus,
        ledger_entry_id: int | None = None,
        failure_reason: str | None = None,
    ) -> TopupRequest:
        row = TopupRequestModel(
            wallet_id=wallet_id,
            customer_id=customer_id,
            method=str(method),
            amount=amount,
            card_last4=card_last4,
            agent_id=agent_id,
            status=str(status),
            ledger_entry_id=ledger_entry_id,
            failure_reason=failure_reason,
        )
        self._session.add(row)
        await self._session.flush()
        return self._to_domain(row)

    async def get_by_id(self, topup_id: int) -> TopupRequest | None:
        row = await self._session.get(TopupRequestModel, topup_id)
        return self._to_domain(row) if row else None

    async def list_for_user(self, user_id: int, limit: int = 50) -> list[TopupRequest]:
        rows = (
            await self._session.execute(
                select(TopupRequestModel)
                .where(
                    (TopupRequestModel.customer_id == user_id)
                    | (TopupRequestModel.agent_id == user_id)
                )
                .order_by(TopupRequestModel.id.desc())
                .limit(limit)
            )
        ).scalars().all()
        return [self._to_domain(r) for r in rows]

    async def get_wallet_id_for_user(self, user_id: int) -> int | None:
        result = await self._session.execute(
            text("SELECT id FROM wallets WHERE user_id = :uid"),
            {"uid": user_id},
        )
        return result.scalar_one_or_none()

    # -- internals --

    def _to_domain(self, row: TopupRequestModel) -> TopupRequest:
        return TopupRequest(
            id=row.id,
            wallet_id=row.wallet_id,
            customer_id=row.customer_id,
            method=TopupMethod(row.method),
            amount=row.amount,
            card_last4=row.card_last4,
            agent_id=row.agent_id,
            status=TopupStatus(row.status),
            ledger_entry_id=row.ledger_entry_id,
            failure_reason=row.failure_reason,
            created_at=row.created_at,
        )
