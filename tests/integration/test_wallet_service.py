from decimal import Decimal as D
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from paylink.accounts.domain import Role
from paylink.wallet.domain import (
    DuplicateOperation,
    HoldAmountMismatch,
    HoldNotFound,
    InsufficientFunds,
    InvalidAmount,
)
from paylink.wallet.repository import WalletNotFound
from paylink.wallet.service import WalletService


async def test_new_wallet_has_zero_balances(factory, make_customer):
    user_id, wallet_id, _ = await make_customer()
    async with factory() as s:
        summary = await WalletService(s).get_summary_for_user(user_id)
    assert summary.wallet_id == wallet_id
    assert summary.currency == "EGP"
    assert summary.available_balance == D("0.00")
    assert summary.held_balance == D("0.00")


async def test_hold_moves_money_and_view_matches(factory, make_customer, fund, balances):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "352.50")
    async with factory() as s:
        await WalletService(s).hold(wallet_id=wallet_id, amount=D("352.50"), payment_ref=uuid4())
    assert await balances(wallet_id) == (D("0.00"), D("352.50"))


async def test_release_returns_funds_after_failed_payment(factory, make_customer, fund, balances):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    ref = uuid4()
    async with factory() as s:
        await WalletService(s).hold(wallet_id=wallet_id, amount=D("60.00"), payment_ref=ref)
    async with factory() as s:
        await WalletService(s).release(wallet_id=wallet_id, amount=D("60.00"), payment_ref=ref)
    assert await balances(wallet_id) == (D("100.00"), D("0.00"))


async def test_charge_finalizes_a_payment(factory, make_customer, fund, balances):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    ref = uuid4()
    async with factory() as s:
        await WalletService(s).hold(wallet_id=wallet_id, amount=D("40.00"), payment_ref=ref)
    async with factory() as s:
        await WalletService(s).charge(wallet_id=wallet_id, amount=D("40.00"), payment_ref=ref)
    assert await balances(wallet_id) == (D("60.00"), D("0.00"))


async def test_insufficient_funds_writes_nothing(factory, make_customer, fund, balances):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "10.00")
    async with factory() as s:
        with pytest.raises(InsufficientFunds):
            await WalletService(s).hold(wallet_id=wallet_id, amount=D("10.01"), payment_ref=uuid4())
    assert await balances(wallet_id) == (D("10.00"), D("0.00"))


async def test_same_hold_twice_is_rejected_not_double_charged(factory, make_customer, fund, balances):
    """Hard case 1 at wallet level: a repeated hold for one payment moves money once."""
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    ref = uuid4()
    async with factory() as s:
        await WalletService(s).hold(wallet_id=wallet_id, amount=D("30.00"), payment_ref=ref)
    async with factory() as s:
        with pytest.raises(DuplicateOperation):
            await WalletService(s).hold(wallet_id=wallet_id, amount=D("30.00"), payment_ref=ref)
    assert await balances(wallet_id) == (D("70.00"), D("30.00"))


async def test_settlement_errors_propagate(factory, make_customer, fund):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    ref = uuid4()
    async with factory() as s:
        with pytest.raises(HoldNotFound):
            await WalletService(s).release(wallet_id=wallet_id, amount=D("5.00"), payment_ref=ref)
    async with factory() as s:
        await WalletService(s).hold(wallet_id=wallet_id, amount=D("20.00"), payment_ref=ref)
    async with factory() as s:
        with pytest.raises(HoldAmountMismatch):
            await WalletService(s).charge(wallet_id=wallet_id, amount=D("10.00"), payment_ref=ref)


async def test_invalid_amount_rejected(factory, make_customer):
    _, wallet_id, _ = await make_customer()
    async with factory() as s:
        with pytest.raises(InvalidAmount):
            await WalletService(s).hold(wallet_id=wallet_id, amount=D("-1"), payment_ref=uuid4())


async def test_agent_commission_credit(factory, make_staff, balances):
    _, agent_wallet, _ = await make_staff(Role.AGENT)
    async with factory() as s:
        await WalletService(s).credit_commission(
            wallet_id=agent_wallet, amount=D("1.00"), payment_ref=uuid4()
        )
    assert await balances(agent_wallet) == (D("1.00"), D("0.00"))


async def test_unknown_wallet(factory):
    async with factory() as s:
        with pytest.raises(WalletNotFound):
            await WalletService(s).hold(wallet_id=999_999_999, amount=D("1.00"), payment_ref=uuid4())
    async with factory() as s:
        with pytest.raises(WalletNotFound):
            await WalletService(s).get_summary_for_user(999_999_999)


async def test_history_is_newest_first_and_paginated(factory, make_customer, fund):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    ref = uuid4()
    async with factory() as s:
        await WalletService(s).hold(wallet_id=wallet_id, amount=D("10.00"), payment_ref=ref)
    async with factory() as s:
        entries = await WalletService(s).history(wallet_id)
        ids = [e.id for e in entries]
        assert ids == sorted(ids, reverse=True)
        assert len(entries) == 3  # topup, hold(available), hold(held)
        assert entries[-1].entry_type.value == "topup"
        page = await WalletService(s).history(wallet_id, limit=1, offset=1)
        assert [e.id for e in page] == [ids[1]]


async def test_audit_log_records_actor_in_same_transaction(factory, make_customer, make_staff, fund):
    _, wallet_id, _ = await make_customer()
    actor_id, _, _ = await make_staff(Role.ADMIN)
    await fund(wallet_id, "50.00")
    ref = uuid4()
    async with factory() as s:
        await WalletService(s).hold(
            wallet_id=wallet_id, amount=D("5.00"), payment_ref=ref,
            actor_id=actor_id, actor_role=Role.ADMIN,
        )
    async with factory() as s:
        rows = (
            await s.execute(
                text(
                    "SELECT a.action, a.actor_user_id, a.actor_role FROM audit_log a "
                    "JOIN ledger_entries l ON a.entity_id = l.id::text "
                    "WHERE l.payment_ref = :r AND a.entity_type = 'ledger_entry'"
                ),
                {"r": ref},
            )
        ).all()
    assert len(rows) == 2  # one audit row per ledger entry of the hold
    assert {r.action for r in rows} == {"ledger.hold"}
    assert {r.actor_user_id for r in rows} == {actor_id}
    assert {r.actor_role for r in rows} == {"admin"}


async def test_ledger_is_append_only(factory, make_customer, fund):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "10.00")
    async with factory() as s:
        with pytest.raises(DBAPIError):
            async with s.begin():
                await s.execute(text("UPDATE ledger_entries SET signed_amount = 999 WHERE wallet_id = :w"), {"w": wallet_id})
    async with factory() as s:
        with pytest.raises(DBAPIError):
            async with s.begin():
                await s.execute(text("DELETE FROM ledger_entries WHERE wallet_id = :w"), {"w": wallet_id})


async def test_runs_inside_callers_transaction(factory, make_customer, fund, balances):
    """The payment module can hold money in its own transaction; the caller commits."""
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    ref = uuid4()
    async with factory() as caller:
        async with caller.begin():
            await WalletService(caller).hold(wallet_id=wallet_id, amount=D("25.00"), payment_ref=ref)
            # not committed yet: another connection still sees the old balance
            assert await balances(wallet_id) == (D("100.00"), D("0.00"))
    assert await balances(wallet_id) == (D("75.00"), D("25.00"))


async def test_caller_rollback_undoes_the_hold(factory, make_customer, fund, balances):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    async with factory() as caller:
        with pytest.raises(RuntimeError):
            async with caller.begin():
                await WalletService(caller).hold(wallet_id=wallet_id, amount=D("25.00"), payment_ref=uuid4())
                raise RuntimeError("payment step failed")
    assert await balances(wallet_id) == (D("100.00"), D("0.00"))
