"""Integration-test fixtures: a real PostgreSQL database with the real migrations.

How it works
------------
* One throw-away database is created per test run and dropped at the end.
* Both migration files in /migrations are applied to it in order.
* Tables like ledger_entries and audit_log are append-only (TRUNCATE is
  forbidden), so tests never clean up. Every test creates its own users with
  random phone numbers instead, which keeps tests independent.

Configuration
-------------
PAYLINK_TEST_DB_ADMIN_URL  a PostgreSQL URL of a role that may CREATE DATABASE
                           (default: postgresql://paylink:paylink@localhost:5432/postgres)

If no server is reachable the integration tests are SKIPPED, not failed.
"""

from __future__ import annotations

import asyncio
import os
import random
import uuid
from decimal import Decimal
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from paylink.accounts.domain import Role
from paylink.accounts.passwords import hash_password
from paylink.accounts.service import AccountsService
from paylink.config import Settings
from paylink.wallet.domain import Wallet
from paylink.wallet.repository import WalletRepository

ADMIN_URL = os.environ.get(
    "PAYLINK_TEST_DB_ADMIN_URL",
    "postgresql://paylink:paylink@localhost:5432/postgres",
)
MIGRATIONS = sorted((Path(__file__).parents[2] / "migrations").glob("V*.sql"))


def pytest_collection_modifyitems(items):
    here = str(Path(__file__).parent)
    for item in items:
        if str(item.path).startswith(here):
            item.add_marker(pytest.mark.integration)


async def _create_database() -> str:
    name = f"paylink_test_{uuid.uuid4().hex[:10]}"
    admin = await asyncpg.connect(ADMIN_URL)
    try:
        await admin.execute(f'CREATE DATABASE "{name}"')
    finally:
        await admin.close()
    dsn = ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    conn = await asyncpg.connect(dsn)
    try:
        for sql_file in MIGRATIONS:
            await conn.execute(sql_file.read_text())
    finally:
        await conn.close()
    return name


async def _drop_database(name: str) -> None:
    admin = await asyncpg.connect(ADMIN_URL)
    try:
        await admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await admin.close()


@pytest.fixture(scope="session")
def database_url():
    try:
        name = asyncio.run(_create_database())
    except (OSError, asyncpg.PostgresError) as exc:
        pytest.skip(f"PostgreSQL not available for integration tests: {exc}")
    yield (
        ADMIN_URL.rsplit("/", 1)[0].replace("postgresql://", "postgresql+asyncpg://")
        + f"/{name}"
    )
    asyncio.run(_drop_database(name))


@pytest.fixture
def settings() -> Settings:
    return Settings(
        bcrypt_rounds=4,
        jwt_secret="integration-test-secret-at-least-32-characters",
    )


@pytest.fixture
async def factory(database_url):
    engine = create_async_engine(database_url, pool_size=10)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def _phone() -> str:
    return "+2010" + "".join(random.choices("0123456789", k=8))


@pytest.fixture
def make_customer(factory, settings):
    """Register a customer through the real service. Returns (user_id, wallet_id, phone)."""

    async def _make(password: str = "abcdef12"):
        phone = _phone()
        async with factory() as session:
            user = await AccountsService(session, settings).register(
                phone=phone, password=password, full_name="Test Customer"
            )
        async with factory() as session:
            wallet_id = await WalletRepository(session).get_wallet_id_for_user(user.id)
        return user.id, wallet_id, phone

    return _make


@pytest.fixture
def make_staff(factory, settings):
    """Insert an agent / support / admin user (+ wallet). Returns (user_id, wallet_id, phone)."""
    from sqlalchemy import text

    async def _make(role: Role, password: str = "abcdef12"):
        phone = _phone()
        pw = hash_password(password, rounds=4)
        async with factory() as session, session.begin():
            user_id = (
                await session.execute(
                    text(
                        "INSERT INTO users (phone, full_name, password_hash, role) "
                        "VALUES (:p, :n, :h, :r) RETURNING id"
                    ),
                    {"p": phone, "n": f"Test {role.value}", "h": pw, "r": role.value},
                )
            ).scalar_one()
            wallet_id = (
                await session.execute(
                    text("INSERT INTO wallets (user_id) VALUES (:u) RETURNING id"),
                    {"u": user_id},
                )
            ).scalar_one()
        return user_id, wallet_id, phone

    return _make


@pytest.fixture
def fund(factory):
    """Add money to a wallet through the real repository (a top-up ledger entry)."""

    async def _fund(wallet_id: int, amount: str):
        async with factory() as session, session.begin():
            repo = WalletRepository(session)
            wallet = await repo.load_for_update(wallet_id)
            await repo.save(wallet_id, wallet.topup(Decimal(amount)))

    return _fund


@pytest.fixture
def balances(factory):
    """Read (available, held) straight from the DB view."""

    async def _balances(wallet_id: int):
        async with factory() as session:
            _, available, held = await WalletRepository(session).get_summary(wallet_id)
            return available, held

    return _balances


@pytest.fixture
def domain_wallet():
    return Wallet
