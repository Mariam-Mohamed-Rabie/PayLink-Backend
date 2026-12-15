"""Biller Catalog domain: pure Python, no I/O."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

GLOBAL_MIN_AMOUNT = Decimal("5.00")
GLOBAL_MAX_AMOUNT = Decimal("10000.00")

_CODE_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")


class FieldType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    PHONE = "phone"
    DATE = "date"


# --- errors ----------------------------------------------------------------

class BillerError(Exception):
    """Base class for biller domain errors."""


class InvalidCode(BillerError): ...
class InvalidAmountRange(BillerError): ...
class InvalidFieldType(BillerError): ...
class InvalidFieldName(BillerError): ...
class DuplicateServiceCode(BillerError): ...
class DuplicateFieldName(BillerError): ...
class BillNotPayable(BillerError): ...
class BillerDisabled(BillerError): ...
class ServiceDisabled(BillerError): ...
class ServiceNotFound(BillerError): ...
class BillerNotFound(BillerError): ...
class CategoryNotFound(BillerError): ...


# --- validators ------------------------------------------------------------

def _validate_code(code: object, kind: str) -> None:
    if not isinstance(code, str) or not _CODE_RE.match(code):
        raise InvalidCode(
            f"{kind} must match ^[a-z][a-z0-9_]{{1,31}}$ (got {code!r})"
        )


def _validate_amount_range(min_amount: object, max_amount: object) -> None:
    if not isinstance(min_amount, Decimal) or not isinstance(max_amount, Decimal):
        raise InvalidAmountRange("amounts must be Decimal")
    if not min_amount.is_finite() or not max_amount.is_finite():
        raise InvalidAmountRange("amounts must be finite")
    if min_amount <= 0:
        raise InvalidAmountRange(f"min_amount must be > 0 (got {min_amount})")
    if max_amount < min_amount:
        raise InvalidAmountRange(
            f"max_amount {max_amount} < min_amount {min_amount}"
        )


# --- value objects ---------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ServiceField:
    name: str
    label: str
    field_type: FieldType
    is_required: bool = True
    display_order: int = 0

    def __post_init__(self) -> None:
        _validate_code(self.name, "field name")
        if not isinstance(self.label, str) or not self.label.strip():
            raise InvalidFieldName("field label cannot be empty")
        if not isinstance(self.field_type, FieldType):
            try:
                object.__setattr__(self, "field_type", FieldType(self.field_type))
            except ValueError:
                raise InvalidFieldType(
                    f"field_type must be one of "
                    f"{[t.value for t in FieldType]}"
                ) from None


@dataclass(frozen=True, slots=True)
class BillerService:
    id: int
    biller_id: int
    code: str
    name: str
    min_amount: Decimal
    max_amount: Decimal
    is_active: bool
    fields: tuple[ServiceField, ...] = ()

    def __post_init__(self) -> None:
        _validate_code(self.code, "service code")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidFieldName("service name cannot be empty")
        _validate_amount_range(self.min_amount, self.max_amount)
        seen: set[str] = set()
        for f in self.fields:
            if f.name in seen:
                raise DuplicateFieldName(f"duplicate field name {f.name!r}")
            seen.add(f.name)

    def required_fields(self) -> tuple[ServiceField, ...]:
        return tuple(f for f in self.fields if f.is_required)

    def effective_min(self, global_min: Decimal) -> Decimal:
        return max(self.min_amount, global_min)

    def effective_max(self, global_max: Decimal) -> Decimal:
        return min(self.max_amount, global_max)

    def accepts_amount(
        self, amount: Decimal, global_min: Decimal, global_max: Decimal
    ) -> bool:
        return (
            self.effective_min(global_min)
            <= amount
            <= self.effective_max(global_max)
        )


@dataclass(frozen=True, slots=True)
class Biller:
    id: int
    category_id: int
    code: str
    name: str
    is_active: bool
    services: tuple[BillerService, ...] = ()

    def __post_init__(self) -> None:
        _validate_code(self.code, "biller code")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidFieldName("biller name cannot be empty")
        seen: set[str] = set()
        for s in self.services:
            if s.code in seen:
                raise DuplicateServiceCode(
                    f"duplicate service code {s.code!r} in biller {self.code!r}"
                )
            seen.add(s.code)

    def active_services(self) -> tuple[BillerService, ...]:
        return tuple(s for s in self.services if s.is_active)


# --- amount validation (A-09: stricter of global and catalog wins) ---------

def validate_amount(
    service: BillerService,
    biller: Biller,
    amount: Decimal,
    global_min: Decimal = GLOBAL_MIN_AMOUNT,
    global_max: Decimal = GLOBAL_MAX_AMOUNT,
) -> None:
    if not isinstance(amount, Decimal):
        raise BillNotPayable("amount must be a Decimal")
    if not amount.is_finite():
        raise BillNotPayable("amount must be finite")
    if not biller.is_active:
        raise BillerDisabled(f"biller {biller.code} is disabled")
    if not service.is_active:
        raise ServiceDisabled(f"service {service.code} is disabled")
    lo = service.effective_min(global_min)
    hi = service.effective_max(global_max)
    if not (lo <= amount <= hi):
        raise BillNotPayable(
            f"amount {amount} outside [{lo}, {hi}] "
            f"(service: {service.min_amount}-{service.max_amount}, "
            f"global: {global_min}-{global_max})"
        )
