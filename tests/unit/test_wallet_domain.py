"""Wallet domain: pure Python, no database."""

from decimal import Decimal
from uuid import uuid4

import pytest

from paylink.wallet.domain import (
    Bucket,
    EntryType,
    HoldAmountMismatch,
    HoldNotFound,
    InsufficientFunds,
    InsufficientHeld,
    InvalidAmount,
    MissingPaymentRef,
    Wallet,
    validate_amount,
)

D = Decimal


def funded(amount="100.00") -> Wallet:
    w = Wallet(1)
    w.topup(D(amount))
    return w


# --- top-up ---------------------------------------------------------------

def test_new_wallet_is_empty():
    w = Wallet(1)
    assert w.available_balance == D("0.00")
    assert w.held_balance == D("0.00")


def test_topup_increases_available_only():
    w = funded("250.50")
    assert w.available_balance == D("250.50")
    assert w.held_balance == D("0.00")


def test_topup_creates_one_ledger_entry():
    entries = Wallet(1).topup(D("10.00"))
    assert len(entries) == 1
    assert entries[0].entry_type is EntryType.TOPUP
    assert entries[0].bucket is Bucket.AVAILABLE
    assert entries[0].payment_ref is None


# --- amount validation ------------------------------------------------------

@pytest.mark.parametrize("bad", [100, 100.5, "100.00", None, True])
def test_non_decimal_amount_rejected(bad):
    with pytest.raises(InvalidAmount):
        Wallet(1).topup(bad)


@pytest.mark.parametrize("bad", [D("0"), D("-1.00"), D("NaN"), D("Infinity"), D("1.001")])
def test_bad_decimal_amount_rejected(bad):
    with pytest.raises(InvalidAmount):
        validate_amount(bad)


def test_amount_with_trailing_zeros_is_accepted():
    assert validate_amount(D("5.0")) == D("5.00")


def test_failed_operation_leaves_wallet_untouched():
    w = funded("50.00")
    with pytest.raises(InsufficientFunds):
        w.hold(D("60.00"), uuid4())
    assert w.available_balance == D("50.00")
    assert len(w.entries) == 1


# --- hold -----------------------------------------------------------------

def test_hold_moves_money_available_to_held():
    w, ref = funded("100.00"), uuid4()
    w.hold(D("40.00"), ref)
    assert w.available_balance == D("60.00")
    assert w.held_balance == D("40.00")


def test_hold_exactly_the_balance_is_allowed():
    w = funded("100.00")
    w.hold(D("100.00"), uuid4())
    assert w.available_balance == D("0.00")


def test_hold_more_than_available_rejected():
    with pytest.raises(InsufficientFunds):
        funded("100.00").hold(D("100.01"), uuid4())


def test_hold_requires_payment_ref():
    with pytest.raises(MissingPaymentRef):
        funded().hold(D("10.00"), None)


# --- release (payment failed) -------------------------------------------------

def test_release_returns_money_to_available():
    w, ref = funded("100.00"), uuid4()
    w.hold(D("40.00"), ref)
    w.release(D("40.00"), ref)
    assert w.available_balance == D("100.00")
    assert w.held_balance == D("0.00")


def test_release_without_hold_rejected():
    with pytest.raises(HoldNotFound):
        funded().release(D("10.00"), uuid4())


def test_release_twice_rejected():
    w, ref = funded(), uuid4()
    w.hold(D("10.00"), ref)
    w.release(D("10.00"), ref)
    with pytest.raises(HoldNotFound):
        w.release(D("10.00"), ref)


def test_release_more_than_held_rejected():
    w, ref = funded(), uuid4()
    w.hold(D("10.00"), ref)
    with pytest.raises(InsufficientHeld):
        w.release(D("10.01"), ref)


def test_partial_release_rejected():
    w, ref = funded(), uuid4()
    w.hold(D("10.00"), ref)
    with pytest.raises(HoldAmountMismatch):
        w.release(D("4.00"), ref)


def test_release_for_other_payment_rejected():
    w = funded()
    w.hold(D("10.00"), uuid4())
    with pytest.raises(HoldNotFound):
        w.release(D("10.00"), uuid4())


# --- charge (payment completed) -------------------------------------------------

def test_charge_consumes_held_money():
    w, ref = funded("100.00"), uuid4()
    w.hold(D("40.00"), ref)
    w.charge(D("40.00"), ref)
    assert w.available_balance == D("60.00")
    assert w.held_balance == D("0.00")


def test_cannot_charge_after_release():
    w, ref = funded(), uuid4()
    w.hold(D("10.00"), ref)
    w.release(D("10.00"), ref)
    with pytest.raises(HoldNotFound):
        w.charge(D("10.00"), ref)


def test_cannot_release_after_charge():
    w, ref = funded(), uuid4()
    w.hold(D("10.00"), ref)
    w.charge(D("10.00"), ref)
    with pytest.raises(HoldNotFound):
        w.release(D("10.00"), ref)


def test_partial_charge_rejected():
    w, ref = funded(), uuid4()
    w.hold(D("10.00"), ref)
    with pytest.raises(HoldAmountMismatch):
        w.charge(D("9.99"), ref)


# --- refund / commission (credits) ------------------------------------------

@pytest.mark.parametrize("op", ["refund", "commission"])
def test_credit_operations_add_to_available(op):
    w = Wallet(1)
    getattr(w, op)(D("12.50"), uuid4())
    assert w.available_balance == D("12.50")


@pytest.mark.parametrize("op", ["refund", "commission"])
def test_credit_operations_require_payment_ref(op):
    with pytest.raises(MissingPaymentRef):
        getattr(Wallet(1), op)(D("1.00"), None)


# --- ledger properties -------------------------------------------------------

def test_balance_is_sum_of_ledger_entries():
    w = funded("100.00")
    r1, r2 = uuid4(), uuid4()
    w.hold(D("30.00"), r1)
    w.hold(D("20.00"), r2)
    w.charge(D("30.00"), r1)
    w.release(D("20.00"), r2)
    rebuilt = Wallet(1, w.entries)
    assert rebuilt.available_balance == w.available_balance == D("70.00")
    assert rebuilt.held_balance == w.held_balance == D("0.00")


def test_entries_property_is_a_copy():
    w = funded()
    assert isinstance(w.entries, tuple)


def test_sequence_never_goes_negative():
    """Greedy sequence of holds: balance and held are never negative."""
    w = funded("100.00")
    for i in range(20):
        try:
            w.hold(D("7.30"), uuid4())
        except InsufficientFunds:
            pass
        assert w.available_balance >= 0
        assert w.held_balance >= 0
    assert w.available_balance + w.held_balance == D("100.00")


def test_hold_writes_a_balanced_pair():
    entries = funded().hold(D("5.00"), uuid4())
    assert sum(e.signed_amount for e in entries) == D("0.00")
    assert {e.bucket for e in entries} == {Bucket.AVAILABLE, Bucket.HELD}
