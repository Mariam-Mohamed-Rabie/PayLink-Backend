"""Money helpers for the Biller Integration module.

PayLink works in Decimal EGP. Some billers speak other formats (ElectroCo v2
uses whole piasters, 100 piasters = 1 EGP) and every biller sends amounts as
text or numbers. These helpers convert in one place so no adapter ever
touches a float.

Pure Python, no I/O.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

PIASTERS_PER_EGP = 100
_TWO_PLACES = Decimal("0.01")


def _check_egp(amount: Decimal) -> None:
    if not amount.is_finite() or amount <= 0:
        raise ValueError("amount must be a positive, finite number")
    if amount.as_tuple().exponent < -2:
        raise ValueError("amount must have at most 2 decimal places")


def egp_to_piasters(amount: Decimal) -> int:
    """350.50 EGP -> 35050 piasters. Exact: no rounding, no floats."""
    if not isinstance(amount, Decimal):
        raise TypeError(f"amount must be a Decimal, not {type(amount).__name__}")
    _check_egp(amount)
    return int(amount * PIASTERS_PER_EGP)


def piasters_to_egp(piasters: int) -> Decimal:
    """35050 piasters -> Decimal('350.50')."""
    if isinstance(piasters, bool) or not isinstance(piasters, int):
        raise TypeError(f"piasters must be an int, not {type(piasters).__name__}")
    if piasters <= 0:
        raise ValueError("piasters must be positive")
    return (Decimal(piasters) / PIASTERS_PER_EGP).quantize(_TWO_PLACES)


def parse_egp(value: object) -> Decimal:
    """Read an EGP amount a biller sent us (text like "350.50", or an int).

    Floats are rejected on purpose: 350.5 may already have lost precision
    before it reached us. Raises ValueError if the value is unusable.
    """
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("money must be sent as text or integer, never as a float")
    if isinstance(value, int):
        amount = Decimal(value)
    elif isinstance(value, str):
        try:
            amount = Decimal(value.strip())
        except InvalidOperation as exc:
            raise ValueError(f"not a valid amount: {value!r}") from exc
    else:
        raise ValueError(f"not a valid amount: {value!r}")
    _check_egp(amount)
    return amount.quantize(_TWO_PLACES)


def format_egp(amount: Decimal) -> str:
    """Decimal -> text with exactly 2 decimals ("50" -> "50.00") for requests."""
    if not isinstance(amount, Decimal):
        raise TypeError(f"amount must be a Decimal, not {type(amount).__name__}")
    _check_egp(amount)
    return f"{amount:.2f}"
