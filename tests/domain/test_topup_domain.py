"""Unit tests for Top-up domain."""

from datetime import datetime, timezone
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

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("good", [
    "4242424242424242",
    "1234567890123",  # 13
    "1234567890123456789",  # 19
    "4242 4242 4242 4242",
    "4242-4242-4242-4242",
])
def test_valid_card_numbers(good):
    digits = validate_card_number(good)
    assert digits.isdigit()
    assert 13 <= len(digits) <= 19


@pytest.mark.parametrize("bad", [
    "abcd424242424242",
    "12345",  # too short
    "1" * 20,  # too long
    "", "123",
    12345, None, 3.14,
])
def test_invalid_card_numbers(bad):
    with pytest.raises(InvalidCardNumber):
        validate_card_number(bad)


def test_last4():
    assert last4("4242424242424242") == "4242"
    assert last4("4242 4242 4242 1234") == "1234"


def _req(**kw):
    defaults = dict(
        id=None,
        wallet_id=1,
        customer_id=1,
        method=TopupMethod.CARD,
        amount=Decimal("100.00"),
        card_last4="4242",
        agent_id=None,
        status=TopupStatus.SUCCESS,
        ledger_entry_id=10,
        failure_reason=None,
        created_at=NOW,
    )
    defaults.update(kw)
    return TopupRequest(**defaults)


def test_card_success_valid():
    _req()


def test_card_missing_last4_rejected():
    with pytest.raises(InvalidTopupState):
        _req(card_last4=None)


def test_card_with_agent_id_rejected():
    with pytest.raises(InvalidTopupState):
        _req(agent_id=99)


def test_agent_cash_valid():
    _req(
        method=TopupMethod.AGENT_CASH,
        card_last4=None,
        agent_id=2,
        customer_id=1,
    )


def test_agent_cash_missing_agent_rejected():
    with pytest.raises(InvalidTopupState):
        _req(method=TopupMethod.AGENT_CASH, card_last4=None, agent_id=None)


def test_agent_cash_with_card_last4_rejected():
    with pytest.raises(InvalidTopupState):
        _req(
            method=TopupMethod.AGENT_CASH,
            card_last4="4242",
            agent_id=2,
        )


def test_agent_equals_customer_rejected():
    with pytest.raises(InvalidTopupState):
        _req(
            method=TopupMethod.AGENT_CASH,
            card_last4=None,
            agent_id=1,
            customer_id=1,
        )


def test_failed_requires_no_ledger_entry():
    with pytest.raises(InvalidTopupState):
        _req(status=TopupStatus.FAILED, ledger_entry_id=10)


def test_failed_requires_reason():
    with pytest.raises(InvalidTopupState):
        _req(status=TopupStatus.FAILED, ledger_entry_id=None, failure_reason=None)


def test_success_requires_ledger_entry():
    with pytest.raises(InvalidTopupState):
        _req(status=TopupStatus.SUCCESS, ledger_entry_id=None)


def test_amount_must_be_decimal_and_positive():
    with pytest.raises(InvalidTopupAmount):
        _req(amount=Decimal("0"))
    with pytest.raises(InvalidTopupAmount):
        _req(amount=Decimal("-5"))
    with pytest.raises(InvalidTopupAmount):
        _req(amount=100)  # int


def test_card_last4_format():
    with pytest.raises(InvalidTopupState):
        _req(card_last4="abcd")
    with pytest.raises(InvalidTopupState):
        _req(card_last4="123")
    with pytest.raises(InvalidTopupState):
        _req(card_last4="12345")
