"""Accounts domain: pure Python, no I/O."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


_E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")


class Role(StrEnum):
    CUSTOMER = "customer"
    AGENT = "agent"
    SUPPORT = "support"
    ADMIN = "admin"


class VerificationLevel(StrEnum):
    BASIC = "basic"
    VERIFIED = "verified"


# --- errors ----------------------------------------------------------------

class AccountsError(Exception):
    """Base class for accounts domain/service errors."""


class InvalidPhone(AccountsError): ...
class InvalidPassword(AccountsError): ...
class InvalidRole(AccountsError): ...
class InvalidFullName(AccountsError): ...
class InvalidVerification(AccountsError): ...
class UserNotFound(AccountsError): ...
class PhoneAlreadyRegistered(AccountsError): ...
class InvalidCredentials(AccountsError): ...
class ForbiddenRole(AccountsError): ...
class CannotBlockSelf(AccountsError): ...


# --- validators ------------------------------------------------------------

def validate_phone(phone: object) -> str:
    if not isinstance(phone, str) or not _E164.match(phone):
        raise InvalidPhone("phone must be E.164 format (e.g. +201234567890)")
    return phone


def validate_password(password: object, min_length: int = 8) -> str:
    if not isinstance(password, str):
        raise InvalidPassword("password must be a string")
    if len(password) < min_length:
        raise InvalidPassword(f"password must be at least {min_length} characters")
    if not any(c.isalpha() for c in password):
        raise InvalidPassword("password must contain at least one letter")
    if not any(c.isdigit() for c in password):
        raise InvalidPassword("password must contain at least one digit")
    return password


def validate_role(role: object) -> Role:
    if isinstance(role, Role):
        return role
    try:
        return Role(role)  # type: ignore[arg-type]
    except ValueError:
        raise InvalidRole(f"role must be one of {[r.value for r in Role]}") from None


def validate_verification_level(level: object) -> VerificationLevel:
    if isinstance(level, VerificationLevel):
        return level
    try:
        return VerificationLevel(level)  # type: ignore[arg-type]
    except ValueError:
        raise InvalidVerification(
            f"verification level must be one of "
            f"{[v.value for v in VerificationLevel]}"
        ) from None


# --- aggregates ------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class User:
    id: int
    phone: str
    full_name: str
    email: str | None
    password_hash: str
    role: Role
    is_active: bool

    def __post_init__(self) -> None:
        validate_phone(self.phone)
        if not isinstance(self.full_name, str) or not self.full_name.strip():
            raise InvalidFullName("full_name cannot be empty")
        object.__setattr__(self, "role", validate_role(self.role))

    def is_customer(self) -> bool:
        return self.role is Role.CUSTOMER


@dataclass(frozen=True, slots=True)
class CustomerProfile:
    user_id: int
    verification_level: VerificationLevel
    verified_at: datetime | None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "verification_level",
            validate_verification_level(self.verification_level),
        )
        verified = self.verification_level is VerificationLevel.VERIFIED
        if verified and self.verified_at is None:
            raise InvalidVerification(
                "verified profile must have verified_at set"
            )
        if not verified and self.verified_at is not None:
            raise InvalidVerification(
                "basic profile must not have verified_at"
            )


def can_upgrade_verification(actor_role: Role) -> bool:
    return actor_role in (Role.SUPPORT, Role.ADMIN)
