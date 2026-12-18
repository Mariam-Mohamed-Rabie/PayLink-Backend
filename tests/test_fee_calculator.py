
from decimal import Decimal

import pytest

from app.modules.payments.services.fee_calculator import (
    FeeCalculator,
    FixedFeeStrategy,
    PercentageFeeStrategy,
    TieredFeeStrategy,
)


@pytest.fixture
def calculator():
    strategies = {
        "electricity": FixedFeeStrategy(Decimal("2.50")),
        "water": FixedFeeStrategy(Decimal("2.50")),
        "mobile": PercentageFeeStrategy(
            Decimal("0.015"),
            Decimal("1.00")
        ),
        "internet": TieredFeeStrategy(
            Decimal("200.00"),
            Decimal("2.00"),
            Decimal("4.00")
        ),
    }

    return FeeCalculator(strategies)


def test_fixed_fee(calculator):
    fee = calculator.calculate_fee(
        "electricity",
        Decimal("100.00")
    )

    assert fee == Decimal("2.50")


def test_percentage_fee(calculator):
    fee = calculator.calculate_fee(
        "mobile",
        Decimal("100.00")
    )

    assert fee == Decimal("1.50000")


def test_percentage_fee_minimum(calculator):
    fee = calculator.calculate_fee(
        "mobile",
        Decimal("50.00")
    )

    assert fee == Decimal("1.00")


def test_tiered_fee_lower_bracket(calculator):
    fee = calculator.calculate_fee(
        "internet",
        Decimal("200.00")
    )

    assert fee == Decimal("2.00")


def test_tiered_fee_upper_bracket(calculator):
    fee = calculator.calculate_fee(
        "internet",
        Decimal("201.00")
    )

    assert fee == Decimal("4.00")


def test_unknown_service_raises_error(calculator):
    with pytest.raises(ValueError):
        calculator.calculate_fee(
            "unknown",
            Decimal("100.00")
        )
def test_percentage_fee_rounding(calculator):
    fee = calculator.calculate_fee(
        "mobile",
        Decimal("101.00")
    )

    assert fee == Decimal("1.52")


def test_active_promotion_waives_service_fee(calculator):
    fee = calculator.calculate_fee(
        "electricity",
        Decimal("100.00"),
        promotion_active=True,
    )

    assert fee == Decimal("0.00")


def test_inactive_promotion_uses_normal_fee(calculator):
    fee = calculator.calculate_fee(
        "electricity",
        Decimal("100.00"),
        promotion_active=False,
    )

    assert fee == Decimal("2.50")
