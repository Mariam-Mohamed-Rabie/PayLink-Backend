from decimal import Decimal

import pytest

from paylink.topup.domain import (
    InvalidCardNumber,
    InvalidTopupAmount,
    InvalidTopupState,
    TopupMethod,
    TopupRequest,
    TopupStatus,
    last4,
    validate_card_number,
)


def test_card_number_strips_spaces_and_dashes():
    assert validate_card_number("4111 1111-1111 1111") == "4111111111111111"
    assert last4("4111111111111111") == "1111"


@pytest.mark.parametrize("bad", ["abcd1234abcd1234", "1234", "1" * 20, "", None, 4111111111111111])
def test_bad_card_numbers(bad):
    with pytest.raises(InvalidCardNumber):
        validate_card_number(bad)


def card_req(**kw):
    base = dict(id=1, wallet_id=1, customer_id=1, method="card", amount=Decimal("50.00"),
                card_last4="1111", agent_id=None, status="success", ledger_entry_id=5,
                failure_reason=None)
    base.update(kw)
    return TopupRequest(**base)


def test_valid_card_topup():
    r = card_req()
    assert r.method is TopupMethod.CARD and r.status is TopupStatus.SUCCESS


def test_valid_agent_topup():
    r = card_req(method="agent_cash", card_last4=None, agent_id=9)
    assert r.method is TopupMethod.AGENT_CASH


@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-5"), Decimal("NaN"), 10])
def test_bad_amounts(amount):
    with pytest.raises(InvalidTopupAmount):
        card_req(amount=amount)


@pytest.mark.parametrize(
    "kw",
    [
        dict(card_last4=None),                                   # card needs last4
        dict(agent_id=9),                                        # card must not have agent
        dict(card_last4="12"),                                   # last4 must be 4 digits
        dict(status="success", ledger_entry_id=None),            # success needs ledger entry
        dict(status="failed", ledger_entry_id=5, failure_reason="x"),  # failed has no entry
        dict(status="failed", ledger_entry_id=None, failure_reason=None),  # failed needs reason
        dict(method="agent_cash", card_last4="1111", agent_id=9),
        dict(method="agent_cash", card_last4=None, agent_id=None),
        dict(method="agent_cash", card_last4=None, agent_id=1),  # agent == customer
    ],
)
def test_inconsistent_requests_rejected(kw):
    with pytest.raises(InvalidTopupState):
        card_req(**kw)
