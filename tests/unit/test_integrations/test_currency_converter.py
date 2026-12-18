"""Unit tests for utils/currency_converter.py (all money maths, no floats)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from paylink.integrations.utils.currency_converter import (
    egp_to_piasters,
    format_egp,
    parse_egp,
    piasters_to_egp,
)


class TestEgpToPiasters:
    @pytest.mark.parametrize(
        ("egp", "piasters"),
        [
            ("350.50", 35050),
            ("350", 35000),
            ("0.01", 1),
            ("1", 100),
            ("19.99", 1999),
            ("1000000.00", 100_000_000),
        ],
    )
    def test_exact_conversion(self, egp: str, piasters: int) -> None:
        assert egp_to_piasters(Decimal(egp)) == piasters

    @pytest.mark.parametrize("bad", ["0", "-5", "10.001", "NaN", "Infinity"])
    def test_rejects_unusable_amounts(self, bad: str) -> None:
        with pytest.raises(ValueError):
            egp_to_piasters(Decimal(bad))

    @pytest.mark.parametrize("bad", [350.5, "350.50", 350, None])
    def test_rejects_non_decimal(self, bad: object) -> None:
        with pytest.raises(TypeError):
            egp_to_piasters(bad)  # type: ignore[arg-type]


class TestPiastersToEgp:
    def test_exact_conversion(self) -> None:
        assert piasters_to_egp(35050) == Decimal("350.50")
        assert piasters_to_egp(1) == Decimal("0.01")

    def test_result_always_has_two_decimals(self) -> None:
        assert str(piasters_to_egp(35000)) == "350.00"

    def test_round_trip_for_many_values(self) -> None:
        for piasters in range(1, 1001):
            assert egp_to_piasters(piasters_to_egp(piasters)) == piasters

    @pytest.mark.parametrize("bad", [350.5, "35050", None, True])
    def test_rejects_non_int(self, bad: object) -> None:
        with pytest.raises(TypeError):
            piasters_to_egp(bad)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad", [0, -1])
    def test_rejects_non_positive(self, bad: int) -> None:
        with pytest.raises(ValueError):
            piasters_to_egp(bad)


class TestParseEgp:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("350.50", Decimal("350.50")),
            (" 350.5 ", Decimal("350.50")),
            ("350", Decimal("350.00")),
            (350, Decimal("350.00")),
        ],
    )
    def test_accepts_text_and_int(self, value: object, expected: Decimal) -> None:
        assert parse_egp(value) == expected

    @pytest.mark.parametrize("bad", [350.5, True, None, [], {}, "abc", "", "1e500x", "NaN", "-1", "0", "1.234"])
    def test_rejects_everything_else(self, bad: object) -> None:
        with pytest.raises(ValueError):
            parse_egp(bad)


class TestFormatEgp:
    def test_always_two_decimals(self) -> None:
        assert format_egp(Decimal("50")) == "50.00"
        assert format_egp(Decimal("50.5")) == "50.50"
        assert format_egp(Decimal("0.01")) == "0.01"

    def test_rejects_float_and_bad_values(self) -> None:
        with pytest.raises(TypeError):
            format_egp(50.0)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            format_egp(Decimal("50.001"))
        with pytest.raises(ValueError):
            format_egp(Decimal("0"))
