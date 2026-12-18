from datetime import datetime, timezone

import pytest

from paylink.accounts.domain import (
    CustomerProfile,
    InvalidFullName,
    InvalidPassword,
    InvalidPhone,
    InvalidRole,
    InvalidVerification,
    Role,
    User,
    VerificationLevel,
    can_upgrade_verification,
    validate_password,
    validate_phone,
    validate_role,
    validate_verification_level,
)


@pytest.mark.parametrize("phone", ["+201000000001", "+14155552671", "+12345678"])
def test_valid_phones(phone):
    assert validate_phone(phone) == phone


@pytest.mark.parametrize(
    "phone", ["01000000001", "+0123456789", "+1234567", "+" + "1" * 16, "+20 100", None, 123]
)
def test_invalid_phones(phone):
    with pytest.raises(InvalidPhone):
        validate_phone(phone)


@pytest.mark.parametrize("pw", ["abcdefg1", "Passw0rd!", "a1" * 10])
def test_valid_passwords(pw):
    assert validate_password(pw) == pw


@pytest.mark.parametrize("pw", ["short1", "allletters", "12345678", None, 12345678])
def test_invalid_passwords(pw):
    with pytest.raises(InvalidPassword):
        validate_password(pw)


def test_role_validation():
    assert validate_role("agent") is Role.AGENT
    assert validate_role(Role.ADMIN) is Role.ADMIN
    with pytest.raises(InvalidRole):
        validate_role("superuser")


def test_verification_level_validation():
    assert validate_verification_level("verified") is VerificationLevel.VERIFIED
    with pytest.raises(InvalidVerification):
        validate_verification_level("gold")


def make_user(**kw):
    base = dict(id=1, phone="+201000000001", full_name="Sara", email=None,
                password_hash="x", role="customer", is_active=True)
    base.update(kw)
    return User(**base)


def test_user_normalizes_role_string():
    u = make_user(role="agent")
    assert u.role is Role.AGENT
    assert not u.is_customer()
    assert make_user().is_customer()


def test_user_rejects_bad_data():
    with pytest.raises(InvalidPhone):
        make_user(phone="123")
    with pytest.raises(InvalidFullName):
        make_user(full_name="   ")
    with pytest.raises(InvalidRole):
        make_user(role="boss")


def test_profile_basic_has_no_verified_at():
    assert CustomerProfile(1, "basic", None).verification_level is VerificationLevel.BASIC
    with pytest.raises(InvalidVerification):
        CustomerProfile(1, "basic", datetime.now(timezone.utc))


def test_profile_verified_needs_verified_at():
    with pytest.raises(InvalidVerification):
        CustomerProfile(1, "verified", None)
    assert CustomerProfile(1, "verified", datetime.now(timezone.utc))


@pytest.mark.parametrize(
    "role,allowed",
    [(Role.SUPPORT, True), (Role.ADMIN, True), (Role.CUSTOMER, False), (Role.AGENT, False)],
)
def test_who_can_upgrade_verification(role, allowed):
    assert can_upgrade_verification(role) is allowed
