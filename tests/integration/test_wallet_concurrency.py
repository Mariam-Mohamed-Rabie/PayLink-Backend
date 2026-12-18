"""Hard case 4: simultaneous payments from one wallet. Balance never goes negative."""

import asyncio
from decimal import Decimal as D
from uuid import uuid4

from paylink.wallet.domain import DuplicateOperation, InsufficientFunds
from paylink.wallet.service import WalletService


async def _try_hold(factory, wallet_id, amount, ref):
    async with factory() as session:
        try:
            await WalletService(session).hold(wallet_id=wallet_id, amount=D(amount), payment_ref=ref)
            return "ok"
        except InsufficientFunds:
            return "insufficient"
        except DuplicateOperation:
            return "duplicate"


async def test_two_simultaneous_payments_only_one_succeeds(factory, make_customer, fund, balances):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    results = await asyncio.gather(
        _try_hold(factory, wallet_id, "80.00", uuid4()),
        _try_hold(factory, wallet_id, "80.00", uuid4()),
    )
    assert sorted(results) == ["insufficient", "ok"]
    assert await balances(wallet_id) == (D("20.00"), D("80.00"))


async def test_many_simultaneous_holds_never_overdraw(factory, make_customer, fund, balances):
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    results = await asyncio.gather(
        *[_try_hold(factory, wallet_id, "30.00", uuid4()) for _ in range(10)]
    )
    assert results.count("ok") == 3
    assert results.count("insufficient") == 7
    available, held = await balances(wallet_id)
    assert available == D("10.00") and held == D("90.00")
    assert available >= 0


async def test_same_payment_sent_twice_at_once_holds_money_once(factory, make_customer, fund, balances):
    """Hard case 1 at the money level: two identical requests race for one payment."""
    _, wallet_id, _ = await make_customer()
    await fund(wallet_id, "100.00")
    ref = uuid4()
    results = await asyncio.gather(
        _try_hold(factory, wallet_id, "40.00", ref),
        _try_hold(factory, wallet_id, "40.00", ref),
    )
    assert sorted(results) == ["duplicate", "ok"]
    assert await balances(wallet_id) == (D("60.00"), D("40.00"))
