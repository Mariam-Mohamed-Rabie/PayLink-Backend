"""The demo seed must run on a fresh database and be safe to run twice."""

from decimal import Decimal as D

from db.seed.seed import seed_all
from paylink.wallet.repository import WalletRepository


async def test_seed_runs_twice_with_same_result(factory):
    await seed_all(factory)
    await seed_all(factory)  # idempotent
    async with factory() as s:
        sara = await WalletRepository(s).get_wallet_id_for_user(
            (await s.execute(__import__("sqlalchemy").text("SELECT id FROM users WHERE phone = '+201000000001'"))).scalar_one()
        )
        _, available, held = await WalletRepository(s).get_summary(sara)
    assert (available, held) == (D("600.00"), D("0.00"))
