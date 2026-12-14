"""Async persistence for refund_requests. Never commits."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.refund.domain import (
    RefundAlreadyRequested,
    RefundRequest,
    RefundStatus,
)
from paylink.refund.models import RefundRequestModel


class RefundRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_refund_request(
        self,
        *,
        payment_ref: UUID,
        wallet_id: int,
        requested_by: int,
        amount: Decimal,
        reason: str,
    ) -> RefundRequest:
        row = RefundRequestModel(
            payment_ref=payment_ref,
            wallet_id=wallet_id,
            requested_by=requested_by,
            amount=amount,
            reason=reason,
            status=str(RefundStatus.PENDING),
        )
        self._session.add(row)
        try:
            await self._session.flush()
        except IntegrityError as e:
            if "uq_refund_one_active_per_payment" in str(e.orig):
                raise RefundAlreadyRequested(
                    f"a live refund already exists for payment {payment_ref}"
                ) from e
            raise
        return self._to_domain(row)

    async def get_by_id(self, refund_id: int) -> RefundRequest | None:
        row = await self._session.get(RefundRequestModel, refund_id)
        return self._to_domain(row) if row else None

    async def list_for_user(
        self, user_id: int, limit: int = 50
    ) -> list[RefundRequest]:
        rows = (
            await self._session.execute(
                select(RefundRequestModel)
                .where(RefundRequestModel.requested_by == user_id)
                .order_by(RefundRequestModel.id.desc())
                .limit(limit)
            )
        ).scalars().all()
        return [self._to_domain(r) for r in rows]

    async def list_pending(self, limit: int = 50) -> list[RefundRequest]:
        rows = (
            await self._session.execute(
                select(RefundRequestModel)
                .where(RefundRequestModel.status == RefundStatus.PENDING)
                .order_by(RefundRequestModel.id.asc())
                .limit(limit)
            )
        ).scalars().all()
        return [self._to_domain(r) for r in rows]

    async def approve(
        self,
        refund_id: int,
        *,
        reviewer_id: int,
        reviewed_at: datetime,
        ledger_entry_id: int,
    ) -> RefundRequest:
        await self._session.execute(
            update(RefundRequestModel)
            .where(RefundRequestModel.id == refund_id)
            .values(
                status=str(RefundStatus.PROCESSED),
                reviewed_by=reviewer_id,
                reviewed_at=reviewed_at,
                refund_ledger_entry_id=ledger_entry_id,
                updated_at=reviewed_at,
            )
        )
        await self._session.flush()
        row = await self._session.get(RefundRequestModel, refund_id)
        assert row is not None
        return self._to_domain(row)

    async def reject(
        self,
        refund_id: int,
        *,
        reviewer_id: int,
        reviewed_at: datetime,
        review_note: str | None,
    ) -> RefundRequest:
        await self._session.execute(
            update(RefundRequestModel)
            .where(RefundRequestModel.id == refund_id)
            .values(
                status=str(RefundStatus.REJECTED),
                reviewed_by=reviewer_id,
                reviewed_at=reviewed_at,
                review_note=review_note,
                updated_at=reviewed_at,
            )
        )
        await self._session.flush()
        row = await self._session.get(RefundRequestModel, refund_id)
        assert row is not None
        return self._to_domain(row)

    async def get_wallet_id_for_user(self, user_id: int) -> int | None:
        result = await self._session.execute(
            text("SELECT id FROM wallets WHERE user_id = :uid"),
            {"uid": user_id},
        )
        return result.scalar_one_or_none()

    # -- internals --

    def _to_domain(self, row: RefundRequestModel) -> RefundRequest:
        return RefundRequest(
            id=row.id,
            payment_ref=row.payment_ref,
            wallet_id=row.wallet_id,
            requested_by=row.requested_by,
            amount=row.amount,
            reason=row.reason,
            status=RefundStatus(row.status),
            reviewed_by=row.reviewed_by,
            reviewed_at=row.reviewed_at,
            review_note=row.review_note,
            refund_ledger_entry_id=row.refund_ledger_entry_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
