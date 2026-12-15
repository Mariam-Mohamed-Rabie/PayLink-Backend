from decimal import Decimal as D
from uuid import uuid4

import pytest

from paylink.accounts.domain import Role
from paylink.refund.domain import (
    Forbidden,
    ForbiddenRole,
    InvalidRefundReason,
    InvalidRefundState,
    PaymentNotFound,
    PaymentNotRefundable,
    PaymentSnapshot,
    PaymentStatus,
    RefundAlreadyRequested,
    RefundNotFound,
    RefundStatus,
)
from paylink.refund.ports import AlwaysCompletedPaymentLookup
from paylink.refund.service import RefundService


class FixedPayments:
    """Test double for the payment port."""

    def __init__(self, snapshot=None):
        self.snapshot = snapshot

    async def get(self, payment_ref):
        return self.snapshot


def completed(customer_id, amount="100.00", status=PaymentStatus.COMPLETED):
    return FixedPayments(PaymentSnapshot(uuid4(), status, D(amount), customer_id))


async def _request(factory, customer_id, port, reason="charged twice"):
    ref = uuid4()
    async with factory() as s:
        return await RefundService(s, port).request_refund(
            customer_id=customer_id, payment_ref=ref, reason=reason
        )


async def test_request_creates_pending_refund_for_bill_amount(factory, make_customer):
    user_id, wallet_id, _ = await make_customer()
    req = await _request(factory, user_id, AlwaysCompletedPaymentLookup(D("350.00"), user_id))
    assert req.status is RefundStatus.PENDING
    assert req.amount == D("350.00") and req.wallet_id == wallet_id


async def test_support_approval_credits_the_wallet_once(factory, make_customer, make_staff, balances):
    user_id, wallet_id, _ = await make_customer()
    support_id, _, _ = await make_staff(Role.SUPPORT)
    port = AlwaysCompletedPaymentLookup(D("100.00"), user_id)
    req = await _request(factory, user_id, port)
    async with factory() as s:
        done = await RefundService(s, port).approve_refund(
            refund_id=req.id, reviewer_id=support_id, reviewer_role=Role.SUPPORT
        )
    assert done.status is RefundStatus.PROCESSED
    assert done.refund_ledger_entry_id is not None and done.reviewed_by == support_id
    assert await balances(wallet_id) == (D("100.00"), D("0.00"))
    async with factory() as s:
        with pytest.raises(InvalidRefundState):  # second approval is rejected
            await RefundService(s, port).approve_refund(
                refund_id=req.id, reviewer_id=support_id, reviewer_role=Role.SUPPORT
            )
    assert await balances(wallet_id) == (D("100.00"), D("0.00"))


async def test_rejection_moves_no_money(factory, make_customer, make_staff, balances):
    user_id, wallet_id, _ = await make_customer()
    support_id, _, _ = await make_staff(Role.SUPPORT)
    port = AlwaysCompletedPaymentLookup(D("100.00"), user_id)
    req = await _request(factory, user_id, port)
    async with factory() as s:
        done = await RefundService(s, port).reject_refund(
            refund_id=req.id, reviewer_id=support_id, reviewer_role=Role.SUPPORT, review_note="not eligible"
        )
    assert done.status is RefundStatus.REJECTED and done.review_note == "not eligible"
    assert await balances(wallet_id) == (D("0.00"), D("0.00"))


async def test_customer_cannot_review(factory, make_customer):
    user_id, _, _ = await make_customer()
    port = AlwaysCompletedPaymentLookup(D("10.00"), user_id)
    req = await _request(factory, user_id, port)
    async with factory() as s:
        with pytest.raises(ForbiddenRole):
            await RefundService(s, port).approve_refund(
                refund_id=req.id, reviewer_id=user_id, reviewer_role=Role.CUSTOMER
            )
        with pytest.raises(ForbiddenRole):
            await RefundService(s, port).list_pending(reviewer_role=Role.CUSTOMER)


async def test_reviewer_cannot_review_own_request(factory, make_staff):
    admin_id, _, _ = await make_staff(Role.ADMIN)
    # an admin user with a wallet requesting their own refund, then approving it
    port = AlwaysCompletedPaymentLookup(D("10.00"), admin_id)
    req = await _request(factory, admin_id, port)
    async with factory() as s:
        with pytest.raises(Forbidden):
            await RefundService(s, port).approve_refund(
                refund_id=req.id, reviewer_id=admin_id, reviewer_role=Role.ADMIN
            )


async def test_duplicate_live_request_rejected(factory, make_customer):
    user_id, _, _ = await make_customer()
    port = completed(user_id)
    ref = port.snapshot.payment_ref
    async with factory() as s:
        await RefundService(s, port).request_refund(customer_id=user_id, payment_ref=ref, reason="x")
    async with factory() as s:
        with pytest.raises(RefundAlreadyRequested):
            await RefundService(s, port).request_refund(customer_id=user_id, payment_ref=ref, reason="again")


async def test_rejected_request_can_be_requested_again(factory, make_customer, make_staff):
    user_id, _, _ = await make_customer()
    support_id, _, _ = await make_staff(Role.SUPPORT)
    port = completed(user_id)
    ref = port.snapshot.payment_ref
    async with factory() as s:
        first = await RefundService(s, port).request_refund(customer_id=user_id, payment_ref=ref, reason="x")
    async with factory() as s:
        await RefundService(s, port).reject_refund(refund_id=first.id, reviewer_id=support_id, reviewer_role=Role.SUPPORT)
    async with factory() as s:
        second = await RefundService(s, port).request_refund(customer_id=user_id, payment_ref=ref, reason="retry")
    assert second.id != first.id


@pytest.mark.parametrize("status", [PaymentStatus.FAILED, PaymentStatus.UNKNOWN, PaymentStatus.REJECTED])
async def test_only_completed_payments_are_refundable(factory, make_customer, status):
    user_id, _, _ = await make_customer()
    with pytest.raises(PaymentNotRefundable):
        await _request(factory, user_id, completed(user_id, status=status))


async def test_payment_must_exist_and_belong_to_requester(factory, make_customer):
    user_id, _, _ = await make_customer()
    other_id, _, _ = await make_customer()
    with pytest.raises(PaymentNotFound):
        await _request(factory, user_id, FixedPayments(None))
    with pytest.raises(Forbidden):
        await _request(factory, user_id, completed(other_id))


async def test_reason_is_required(factory, make_customer):
    user_id, _, _ = await make_customer()
    with pytest.raises(InvalidRefundReason):
        await _request(factory, user_id, completed(user_id), reason="  ")


async def test_visibility_rules(factory, make_customer, make_staff):
    user_id, _, _ = await make_customer()
    other_id, _, _ = await make_customer()
    support_id, _, _ = await make_staff(Role.SUPPORT)
    port = AlwaysCompletedPaymentLookup(D("10.00"), user_id)
    req = await _request(factory, user_id, port)
    async with factory() as s:
        svc = RefundService(s, port)
        assert (await svc.get_refund(refund_id=req.id, requesting_user_id=user_id, role=Role.CUSTOMER)).id == req.id
        assert (await svc.get_refund(refund_id=req.id, requesting_user_id=support_id, role=Role.SUPPORT)).id == req.id
        with pytest.raises(Forbidden):
            await svc.get_refund(refund_id=req.id, requesting_user_id=other_id, role=Role.CUSTOMER)
        with pytest.raises(RefundNotFound):
            await svc.get_refund(refund_id=999_999_999, requesting_user_id=user_id, role=Role.CUSTOMER)
        assert req.id in [r.id for r in await svc.list_pending(reviewer_role=Role.SUPPORT, limit=200)]
        assert [r.id for r in await svc.list_mine(user_id=user_id)] == [req.id]
