from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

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

NOW = datetime.now(timezone.utc)


def req(**kw):
    base = dict(id=1, payment_ref=uuid4(), wallet_id=1, requested_by=1,
                amount=Decimal("100.00"), reason="duplicate", status="pending")
    base.update(kw)
    return RefundRequest(**base)


def test_pending_request():
    r = req()
    assert r.status is RefundStatus.PENDING
    assert r.can_be_reviewed() and not r.is_final()


def test_processed_request_is_final():
    r = req(status="processed", reviewed_by=2, reviewed_at=NOW, refund_ledger_entry_id=9)
    assert r.is_final() and not r.can_be_reviewed()


def test_rejected_request_cannot_be_reviewed_again():
    r = req(status="rejected", reviewed_by=2, reviewed_at=NOW)
    assert not r.can_be_reviewed()


@pytest.mark.parametrize("reason", ["", "   ", None])
def test_reason_required(reason):
    with pytest.raises(InvalidRefundReason):
        req(reason=reason)


@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-1"), Decimal("NaN"), 5])
def test_amount_must_be_positive_decimal(amount):
    with pytest.raises(InvalidRefundAmount):
        req(amount=amount)


@pytest.mark.parametrize(
    "kw",
    [
        dict(status="pending", reviewed_by=2, reviewed_at=NOW),            # pending with reviewer
        dict(status="approved"),                                           # approved w/o reviewer
        dict(status="rejected", reviewed_by=2, reviewed_at=NOW, refund_ledger_entry_id=3),
        dict(status="processed", reviewed_by=2, reviewed_at=NOW),          # no ledger entry
        dict(status="processed", reviewed_by=1, reviewed_at=NOW, refund_ledger_entry_id=3),  # self-review
        dict(review_note="x"),                                             # note without reviewer
        dict(payment_ref="not-a-uuid"),
        dict(wallet_id=0),
    ],
)
def test_inconsistent_states_rejected(kw):
    with pytest.raises(InvalidRefundState):
        req(**kw)


def test_payment_snapshot_validation():
    ok = PaymentSnapshot(uuid4(), PaymentStatus.COMPLETED, Decimal("10.00"), 3)
    assert ok.customer_id == 3
    with pytest.raises(InvalidRefundState):
        PaymentSnapshot(uuid4(), PaymentStatus.COMPLETED, Decimal("0"), 3)
    with pytest.raises(InvalidRefundState):
        PaymentSnapshot(uuid4(), "Completed", Decimal("10.00"), 3)
    with pytest.raises(InvalidRefundState):
        PaymentSnapshot(uuid4(), PaymentStatus.COMPLETED, Decimal("10.00"), 0)
