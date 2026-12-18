from decimal import Decimal as D

import pytest
from sqlalchemy import text

from paylink.accounts.domain import Role
from paylink.topup.domain import CustomerNotFound, Forbidden, InvalidCardNumber, TopupStatus
from paylink.topup.service import TopupService
from paylink.wallet.domain import InvalidAmount


async def test_card_topup_credits_wallet_and_records_request(factory, settings, make_customer, balances):
    user_id, wallet_id, _ = await make_customer()
    async with factory() as s:
        req = await TopupService(s, settings).card_topup(
            customer_id=user_id, card_number="4111 1111 1111 1111", amount=D("150.00")
        )
    assert req.status is TopupStatus.SUCCESS
    assert req.card_last4 == "1111"
    assert req.ledger_entry_id is not None
    assert await balances(wallet_id) == (D("150.00"), D("0.00"))


async def test_full_card_number_is_never_stored(factory, settings, make_customer):
    user_id, _, _ = await make_customer()
    async with factory() as s:
        req = await TopupService(s, settings).card_topup(
            customer_id=user_id, card_number="4111111111111111", amount=D("10.00")
        )
    async with factory() as s:
        row = (await s.execute(text("SELECT * FROM topup_requests WHERE id = :i"), {"i": req.id})).one()
    assert "4111111111111111" not in str(tuple(row))


async def test_declined_test_card_records_failure_without_moving_money(factory, settings, make_customer, balances):
    user_id, wallet_id, _ = await make_customer()
    async with factory() as s:
        req = await TopupService(s, settings).card_topup(
            customer_id=user_id, card_number="4000000000000002", amount=D("100.00")
        )
    assert req.status is TopupStatus.FAILED
    assert req.failure_reason == "test card declined"
    assert req.ledger_entry_id is None
    assert await balances(wallet_id) == (D("0.00"), D("0.00"))


async def test_invalid_card_and_amount_rejected(factory, settings, make_customer):
    user_id, _, _ = await make_customer()
    async with factory() as s:
        with pytest.raises(InvalidCardNumber):
            await TopupService(s, settings).card_topup(customer_id=user_id, card_number="12", amount=D("10.00"))
    async with factory() as s:
        with pytest.raises(InvalidAmount):
            await TopupService(s, settings).card_topup(
                customer_id=user_id, card_number="4111111111111111", amount=D("0")
            )


async def test_agent_cash_topup(factory, settings, make_customer, make_staff, balances):
    customer_id, wallet_id, phone = await make_customer()
    agent_id, _, _ = await make_staff(Role.AGENT)
    async with factory() as s:
        req = await TopupService(s, settings).agent_cash_topup(
            agent_id=agent_id, customer_phone=phone, amount=D("200.00")
        )
    assert req.agent_id == agent_id and req.customer_id == customer_id
    assert await balances(wallet_id) == (D("200.00"), D("0.00"))


async def test_agent_cash_requires_an_agent(factory, settings, make_customer):
    customer_id, _, phone = await make_customer()
    other_id, _, _ = await make_customer()
    async with factory() as s:
        with pytest.raises(Forbidden):
            await TopupService(s, settings).agent_cash_topup(
                agent_id=other_id, customer_phone=phone, amount=D("10.00")
            )


async def test_agent_cash_unknown_customer_phone(factory, settings, make_staff):
    agent_id, _, _ = await make_staff(Role.AGENT)
    async with factory() as s:
        with pytest.raises(CustomerNotFound):
            await TopupService(s, settings).agent_cash_topup(
                agent_id=agent_id, customer_phone="+201999999999", amount=D("10.00")
            )


async def test_topup_audit_row_names_the_actor(factory, settings, make_customer, make_staff):
    customer_id, wallet_id, phone = await make_customer()
    agent_id, _, _ = await make_staff(Role.AGENT)
    async with factory() as s:
        req = await TopupService(s, settings).agent_cash_topup(
            agent_id=agent_id, customer_phone=phone, amount=D("20.00")
        )
    async with factory() as s:
        row = (
            await s.execute(
                text("SELECT actor_user_id, actor_role, action FROM audit_log WHERE entity_id = :e AND entity_type = 'ledger_entry'"),
                {"e": str(req.ledger_entry_id)},
            )
        ).one()
    assert (row.actor_user_id, row.actor_role, row.action) == (agent_id, "agent", "ledger.topup")


async def test_history_and_lookup_permissions(factory, settings, make_customer):
    user_id, _, _ = await make_customer()
    other_id, _, _ = await make_customer()
    async with factory() as s:
        req = await TopupService(s, settings).card_topup(
            customer_id=user_id, card_number="4111111111111111", amount=D("10.00")
        )
    async with factory() as s:
        assert (await TopupService(s, settings).get_topup(topup_id=req.id, requesting_user_id=user_id)).id == req.id
        with pytest.raises(Forbidden):
            await TopupService(s, settings).get_topup(topup_id=req.id, requesting_user_id=other_id)
        assert [r.id for r in await TopupService(s, settings).list_mine(user_id=user_id)] == [req.id]
