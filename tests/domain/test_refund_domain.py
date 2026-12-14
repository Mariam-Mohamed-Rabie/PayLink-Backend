"""Unit tests for Refund domain."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from paylink.refund.domain import (
    InvalidRefundAmount,
    InvalidRefundReason,
    InvalidRefundState,
    PaymentSnapshot,
    PaymentStatus,
    RefundRequest,
    RefundStatus,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
REF = UUID(int=1)


def _pending(**kw):
    defaults = dict(
        id=None, payment_ref=REF, wallet_id=1, requested_by=10,
        amount=Decimal("100.00"), reason="paid by mistake",
        status=RefundStatus.PENDING,
    )
    defaults.update(kw)
    return RefundRequest(**defaults)


def test_pending_valid():
    r = _pending()
    assert r.can_be_reviewed() is True
    assert r.is_final() is False


def test_pending_rejects_reviewer_set():
    with pytest.raises(InvalidRefundState):
        _pending(reviewed_by=20)


def test_processed_valid():
    _pending(
        status=RefundStatus.PROCESSED,
        reviewed_by=20, reviewed_at=NOW, refund_ledger_entry_id=999,
    )


def test_processed_requires_all_three():
    for missing in ("reviewed_by", "reviewed_at", "refund_ledger_entry_id"):
        kw = dict(
            status=RefundStatus.PROCESSED,
            reviewed_by=20, reviewed_at=NOW, refund_ledger_entry_id=999,
        )
        kw[missing] = None
        with pytest.raises(InvalidRefundState):
            _pending(**kw)


def test_approved_valid():
    _pending(
        status=RefundStatus.APPROVED,
        reviewed_by=20, reviewed_at=NOW,
    )


def test_rejected_valid():
    _pending(
        status=RefundStatus.REJECTED,
        reviewed_by=20, reviewed_at=NOW, review_note="no",
    )


def test_reviewer_must_differ_from_requester():
    with pytest.raises(InvalidRefundState):
        _pending(
            status=RefundStatus.REJECTED,
            reviewed_by=10,  # same as requested_by
            reviewed_at=NOW,
        )


def test_review_note_requires_reviewer():
    with pytest.raises(InvalidRefundState):
        _pending(review_note="note without reviewer")


def test_amount_must_be_positive_decimal():
    with pytest.raises(InvalidRefundAmount):
        _pending(amount=Decimal("0"))
    with pytest.raises(InvalidRefundAmount):
        _pending(amount=Decimal("-5"))
    with pytest.raises(InvalidRefundAmount):
        _pending(amount=100)  # int


def test_reason_must_be_non_empty():
    with pytest.raises(InvalidRefundReason):
        _pending(reason="")
    with pytest.raises(InvalidRefundReason):
        _pending(reason="   ")


def test_payment_ref_must_be_uuid():
    with pytest.raises(InvalidRefundState):
        _pending(payment_ref="not-a-uuid")


def test_wallet_and_requester_positive():
    with pytest.raises(InvalidRefundState):
        _pending(wallet_id=0)
    with pytest.raises(InvalidRefundState):
        _pending(requested_by=-1)


def test_payment_snapshot_valid():
    s = PaymentSnapshot(
        payment_ref=REF, status=PaymentStatus.COMPLETED,
        bill_amount=Decimal("350.00"), customer_id=42,
    )
    assert s.customer_id == 42


def test_payment_snapshot_bill_amount_positive():
    with pytest.raises(InvalidRefundState):
        PaymentSnapshot(
            payment_ref=REF, status=PaymentStatus.COMPLETED,
            bill_amount=Decimal("0"), customer_id=42,
        )
