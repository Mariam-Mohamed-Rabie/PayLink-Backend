"""Refund service: request, approve (with credit), reject."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.domain import Role
from paylink.refund.domain import (
    Forbidden,
    ForbiddenRole,
    InvalidRefundReason,
    InvalidRefundState,
    PaymentNotFound,
    PaymentNotRefundable,
    PaymentStatus,
    RefundNotFound,
    RefundRequest,
)
from paylink.refund.ports import PaymentLookupPort
from paylink.refund.repository import RefundRepository
from paylink.wallet.repository import WalletNotFound, WalletRepository


class RefundService:
    def __init__(
        self,
        session: AsyncSession,
        payment_port: PaymentLookupPort,
    ) -> None:
        self._session = session
        self._port = payment_port
        self._repo = RefundRepository(session)
        self._wallet_repo = WalletRepository(session)

    # -- customer operations --

    async def request_refund(
        self, *, customer_id: int, payment_ref: UUID, reason: str
    ) -> RefundRequest:
        if not reason or not reason.strip():
            raise InvalidRefundReason("reason cannot be empty")

        payment = await self._port.get(payment_ref)
        if payment is None:
            raise PaymentNotFound(f"payment {payment_ref} not found")
        if payment.customer_id != customer_id:
            raise Forbidden("not your payment")
        if payment.status is not PaymentStatus.COMPLETED:
            raise PaymentNotRefundable(
                f"payment {payment_ref} is {payment.status.value}, "
                "only Completed can be refunded"
            )

        # Reads stay inside the transaction block (see TopupService note).
        async with self._session.begin():
            wallet_id = await self._repo.get_wallet_id_for_user(customer_id)
            if wallet_id is None:
                raise WalletNotFound(f"no wallet for user {customer_id}")
            return await self._repo.create_refund_request(
                payment_ref=payment_ref,
                wallet_id=wallet_id,
                requested_by=customer_id,
                amount=payment.bill_amount,
                reason=reason,
            )

    async def get_refund(
        self,
        *,
        refund_id: int,
        requesting_user_id: int,
        role: Role,
    ) -> RefundRequest:
        req = await self._repo.get_by_id(refund_id)
        if req is None:
            raise RefundNotFound(f"refund {refund_id} not found")
        if role in (Role.SUPPORT, Role.ADMIN):
            return req
        if req.requested_by != requesting_user_id:
            raise Forbidden("not your refund")
        return req

    async def list_mine(
        self, *, user_id: int, limit: int = 50
    ) -> list[RefundRequest]:
        return await self._repo.list_for_user(user_id, limit=limit)

    # -- support operations --

    async def list_pending(
        self, *, reviewer_role: Role, limit: int = 50
    ) -> list[RefundRequest]:
        if reviewer_role not in (Role.SUPPORT, Role.ADMIN):
            raise ForbiddenRole("only support or admin may list pending refunds")
        return await self._repo.list_pending(limit=limit)

    async def approve_refund(
        self,
        *,
        refund_id: int,
        reviewer_id: int,
        reviewer_role: Role,
    ) -> RefundRequest:
        if reviewer_role not in (Role.SUPPORT, Role.ADMIN):
            raise ForbiddenRole("only support or admin may approve")

        async with self._session.begin():
            req = await self._repo.get_by_id(refund_id)
            if req is None:
                raise RefundNotFound(f"refund {refund_id} not found")
            if not req.can_be_reviewed():
                raise InvalidRefundState(
                    f"refund {refund_id} is {req.status.value}, cannot approve"
                )
            if reviewer_id == req.requested_by:
                raise Forbidden("cannot review own refund request")

            await self._set_actor(reviewer_id, reviewer_role)
            wallet = await self._wallet_repo.load_for_update(req.wallet_id)
            entries = wallet.refund(req.amount, req.payment_ref)
            entry_ids = await self._wallet_repo.save(req.wallet_id, entries)
            return await self._repo.approve(
                refund_id,
                reviewer_id=reviewer_id,
                reviewed_at=datetime.now(timezone.utc),
                ledger_entry_id=entry_ids[0],
            )

    async def reject_refund(
        self,
        *,
        refund_id: int,
        reviewer_id: int,
        reviewer_role: Role,
        review_note: str | None = None,
    ) -> RefundRequest:
        if reviewer_role not in (Role.SUPPORT, Role.ADMIN):
            raise ForbiddenRole("only support or admin may reject")

        async with self._session.begin():
            req = await self._repo.get_by_id(refund_id)
            if req is None:
                raise RefundNotFound(f"refund {refund_id} not found")
            if not req.can_be_reviewed():
                raise InvalidRefundState(
                    f"refund {refund_id} is {req.status.value}, cannot reject"
                )
            if reviewer_id == req.requested_by:
                raise Forbidden("cannot review own refund request")

            await self._set_actor(reviewer_id, reviewer_role)
            return await self._repo.reject(
                refund_id,
                reviewer_id=reviewer_id,
                reviewed_at=datetime.now(timezone.utc),
                review_note=review_note,
            )

    # -- internals --

    async def _set_actor(self, actor_id: int, role: Role) -> None:
        await self._session.execute(
            text(
                "SELECT set_config('app.actor_user_id', :uid, true), "
                "set_config('app.actor_role', :role, true)"
            ),
            {"uid": str(actor_id), "role": role.value},
        )
