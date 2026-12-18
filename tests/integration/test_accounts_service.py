import pytest
from sqlalchemy import text

from paylink.accounts.auth import decode_token
from paylink.accounts.domain import (
    CannotBlockSelf,
    ForbiddenRole,
    InvalidCredentials,
    InvalidPassword,
    InvalidPhone,
    PhoneAlreadyRegistered,
    Role,
    UserNotFound,
    VerificationLevel,
)
from paylink.accounts.repository import UserRepository
from paylink.accounts.service import AccountsService


async def test_register_creates_customer_profile_and_wallet(factory, settings, make_customer):
    user_id, wallet_id, phone = await make_customer()
    async with factory() as s:
        user = await AccountsService(s, settings).get_user(user_id)
        profile = await UserRepository(s).get_customer_profile(user_id)
    assert user.role is Role.CUSTOMER and user.is_active
    assert user.password_hash != "abcdef12"
    assert profile.verification_level is VerificationLevel.BASIC
    assert wallet_id is not None


async def test_duplicate_phone_rejected(factory, settings, make_customer):
    _, _, phone = await make_customer()
    async with factory() as s:
        with pytest.raises(PhoneAlreadyRegistered):
            await AccountsService(s, settings).register(phone=phone, password="abcdef12", full_name="Dup")


async def test_register_validates_input(factory, settings):
    async with factory() as s:
        with pytest.raises(InvalidPhone):
            await AccountsService(s, settings).register(phone="0100", password="abcdef12", full_name="X")
        with pytest.raises(InvalidPassword):
            await AccountsService(s, settings).register(phone="+201000000999", password="weak", full_name="X")


async def test_failed_registration_leaves_no_partial_rows(factory, settings):
    """Registration is one transaction: a rejected user must not leave a wallet behind."""
    async with factory() as s:
        before = (await s.execute(text("SELECT count(*) FROM wallets"))).scalar_one()
    async with factory() as s:
        with pytest.raises(Exception):
            await AccountsService(s, settings).register(phone="+201000000998", password="abcdef12", full_name="   ")
    async with factory() as s:
        after = (await s.execute(text("SELECT count(*) FROM wallets"))).scalar_one()
    assert before == after


async def test_register_ignores_any_role_input(factory, settings):
    """The service has no role parameter: everyone who registers is a customer."""
    import inspect
    assert "role" not in inspect.signature(AccountsService.register).parameters


async def test_login_returns_token_for_the_right_user(factory, settings, make_customer):
    user_id, _, phone = await make_customer()
    async with factory() as s:
        token = await AccountsService(s, settings).login(phone=phone, password="abcdef12")
    payload = decode_token(token, settings=settings)
    assert payload["sub"] == str(user_id) and payload["role"] == "customer"


async def test_wrong_password_and_unknown_phone_give_the_same_error(factory, settings, make_customer):
    _, _, phone = await make_customer()
    async with factory() as s:
        with pytest.raises(InvalidCredentials) as a:
            await AccountsService(s, settings).login(phone=phone, password="wrong-pass1")
        with pytest.raises(InvalidCredentials) as b:
            await AccountsService(s, settings).login(phone="+201888888888", password="abcdef12")
    assert str(a.value) == str(b.value)


async def test_support_can_upgrade_verification_and_it_is_idempotent(factory, settings, make_customer):
    user_id, _, _ = await make_customer()
    async with factory() as s:
        profile = await AccountsService(s, settings).upgrade_verification(user_id=user_id, actor_role=Role.SUPPORT)
    assert profile.verification_level is VerificationLevel.VERIFIED and profile.verified_at
    async with factory() as s:
        again = await AccountsService(s, settings).upgrade_verification(user_id=user_id, actor_role=Role.ADMIN)
    assert again.verified_at == profile.verified_at


async def test_customer_cannot_upgrade_verification(factory, settings, make_customer):
    user_id, _, _ = await make_customer()
    async with factory() as s:
        with pytest.raises(ForbiddenRole):
            await AccountsService(s, settings).upgrade_verification(user_id=user_id, actor_role=Role.CUSTOMER)


async def test_upgrade_unknown_user(factory, settings):
    async with factory() as s:
        with pytest.raises(UserNotFound):
            await AccountsService(s, settings).upgrade_verification(user_id=999_999_999, actor_role=Role.ADMIN)


async def test_block_and_unblock(factory, settings, make_customer, make_staff):
    user_id, _, _ = await make_customer()
    support_id, _, _ = await make_staff(Role.SUPPORT)
    async with factory() as s:
        blocked = await AccountsService(s, settings).block_user(user_id=user_id, actor_id=support_id, actor_role=Role.SUPPORT)
    assert blocked.is_active is False
    async with factory() as s:  # idempotent
        assert (await AccountsService(s, settings).block_user(user_id=user_id, actor_id=support_id, actor_role=Role.SUPPORT)).is_active is False
    async with factory() as s:
        assert (await AccountsService(s, settings).unblock_user(user_id=user_id, actor_role=Role.ADMIN)).is_active is True


async def test_block_rules(factory, settings, make_customer, make_staff):
    customer_id, _, _ = await make_customer()
    support_id, _, _ = await make_staff(Role.SUPPORT)
    admin_id, _, _ = await make_staff(Role.ADMIN)
    async with factory() as s:
        svc = AccountsService(s, settings)
        with pytest.raises(ForbiddenRole):
            await svc.block_user(user_id=customer_id, actor_id=customer_id + 1, actor_role=Role.CUSTOMER)
        with pytest.raises(CannotBlockSelf):
            await svc.block_user(user_id=support_id, actor_id=support_id, actor_role=Role.SUPPORT)
        with pytest.raises(ForbiddenRole):
            await svc.block_user(user_id=admin_id, actor_id=support_id, actor_role=Role.SUPPORT)
        with pytest.raises(UserNotFound):
            await svc.block_user(user_id=999_999_999, actor_id=support_id, actor_role=Role.SUPPORT)
        with pytest.raises(ForbiddenRole):
            await svc.unblock_user(user_id=customer_id, actor_role=Role.CUSTOMER)
