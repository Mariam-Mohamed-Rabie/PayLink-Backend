"""Idempotent full-system seed for PayLink demo.

Usage:
    PAYLINK_DB_URL=postgresql+asyncpg://... python -m db.seed.seed

Or programmatically:
    from db.seed.seed import seed_all
    await seed_all(session_factory)

Idempotency:
- Users / profiles / wallets / config / categories / billers / services /
  fields: ON CONFLICT on their natural UNIQUE constraint.
- Ledger entries (topups): deterministic payment_ref UUID per
  (phone, amount) so the existing UNIQUE (wallet_id, payment_ref, entry_type,
  bucket) makes them idempotent. The DB CHECK allows non-NULL payment_ref on
  topup entries (entry_type='topup' OR payment_ref IS NOT NULL).
- topup_requests: ON CONFLICT (ledger_entry_id) DO NOTHING.
- refund_requests: NOT EXISTS check on payment_ref (partial unique index is
  not directly targetable with ON CONFLICT).

After seed:
- Sara  (+201000000001): wallet = 500.00 (topup) + 100.00 (refund) = 600.00
- Layla (+201000000005): wallet = 1500.00
- Ahmed (+201000000002): wallet = 100.00
- 5 users, 3 billers, 3 services, 3 topup_requests, 2 refund_requests.
- Audit actor for all seed ledger entries: Karim (admin).
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from paylink.accounts.passwords import hash_password

DEMO_PASSWORD = "Test1234"
SEED_CREATED_AT = datetime(2026, 1, 1, tzinfo=timezone.utc)  # asyncpg needs a datetime, not a str


def _fixed_ref(label: str) -> UUID:
    """Deterministic UUID. Used to make seed inserts idempotent."""
    return UUID(bytes=hashlib.sha256(label.encode()).digest()[:16])


# --- data ------------------------------------------------------------------

USERS = [
    # (phone, full_name, role, verification_level or None)
    ("+201000000001", "Sara Customer", "customer", "basic"),
    ("+201000000002", "Ahmed Agent", "agent", None),
    ("+201000000003", "Mona Support", "support", None),
    ("+201000000004", "Karim Admin", "admin", None),
    ("+201000000005", "Layla Verified", "customer", "verified"),
]

INITIAL_BALANCES = [
    # (phone, amount)
    ("+201000000001", Decimal("500.00")),
    ("+201000000005", Decimal("1500.00")),
    ("+201000000002", Decimal("100.00")),
]

TOPUP_DEMO = [
    # (phone, amount, card_last4)
    ("+201000000001", Decimal("500.00"), "4242"),
    ("+201000000005", Decimal("1500.00"), "4242"),
    ("+201000000002", Decimal("100.00"), "5555"),
]

CATEGORIES = [
    ("utilities", "Utilities"),
    ("mobile", "Mobile Operators"),
    ("internet", "Internet Providers"),
]

BILLERS = [
    ("electroco", "ElectroCo", "utilities"),
    ("aquaco", "AquaCo", "utilities"),
    ("topupnet", "TopUpNet", "mobile"),
]

SERVICES = [
    # (biller_code, code, name, min_amount, max_amount, fields)
    ("electroco", "electricity", "Electricity", "5.00", "10000.00", [
        ("meter_number", "Meter Number", "text", True),
    ]),
    ("aquaco", "water", "Water", "10.00", "2000.00", [
        ("account_number", "Account Number", "text", True),
    ]),
    ("topupnet", "mobile_topup", "Mobile Top-up", "5.00", "500.00", [
        ("phone_number", "Phone Number", "phone", True),
    ]),
]

# JSONB values as they should appear in the config table.
# Money as JSON strings (Decimal precision convention).
CONFIG = {
    "global.min_amount": '"5.00"',
    "global.max_amount": '"10000.00"',
    "limits.daily_basic": '"5000.00"',
    "limits.daily_verified": '"30000.00"',
    "fees.electricity": '"2.50"',
    "fees.water": '"2.50"',
    "fees.mobile_percentage": '"1.5"',
    "fees.mobile_min": '"1.00"',
    "fees.internet_up_to_200": '"2.00"',
    "fees.internet_above_200": '"4.00"',
    "commission.agent_percentage": '"40"',
    "velocity.max_payments": "5",
    "velocity.window_seconds": "60",
    "velocity.block_minutes": "10",
    "biller.timeout_seconds": "10",
    "retry.delays_minutes": "[1, 5, 15]",
    "notification.retry_count": "3",
    "promotion.biller_code": '"electroco"',
    "promotion.start": '"2026-01-01T00:00:00+02:00"',
    "promotion.end": '"2026-12-31T23:59:59+02:00"',
}


# --- seed functions --------------------------------------------------------

async def _seed_users(session: AsyncSession) -> None:
    pw_hash = hash_password(DEMO_PASSWORD, rounds=4)
    for phone, name, role, verification in USERS:
        user_id = (await session.execute(text("""
            INSERT INTO users (phone, full_name, password_hash, role)
            VALUES (:p, :n, :h, :r)
            ON CONFLICT (phone) DO NOTHING
            RETURNING id
        """), {"p": phone, "n": name, "h": pw_hash, "r": role})).scalar_one_or_none()

        if user_id is None:
            user_id = (await session.execute(text(
                "SELECT id FROM users WHERE phone = :p"
            ), {"p": phone})).scalar_one()

        if role == "customer":
            await session.execute(text("""
                INSERT INTO customer_profiles
                    (user_id, role, verification_level, verified_at)
                VALUES (:u, 'customer', :lvl, :va)
                ON CONFLICT (user_id) DO NOTHING
            """), {
                "u": user_id,
                "lvl": verification,
                "va": (
                    datetime(2026, 1, 1, tzinfo=timezone.utc)
                    if verification == "verified" else None
                ),
            })

        await session.execute(text("""
            INSERT INTO wallets (user_id) VALUES (:u)
            ON CONFLICT (user_id) DO NOTHING
        """), {"u": user_id})


async def _set_actor_admin(session: AsyncSession) -> None:
    admin_id = (await session.execute(text(
        "SELECT id FROM users WHERE phone = '+201000000004'"
    ))).scalar_one()
    await session.execute(text("""
        SELECT set_config('app.actor_user_id', :uid, true),
               set_config('app.actor_role', 'admin', true)
    """), {"uid": str(admin_id)})


async def _seed_config(session: AsyncSession) -> None:
    admin_id = (await session.execute(text(
        "SELECT id FROM users WHERE phone = '+201000000004'"
    ))).scalar_one()
    for key, value_json in CONFIG.items():
        await session.execute(text("""
            INSERT INTO config (key, value, updated_by)
            VALUES (:k, CAST(:v AS jsonb), :u)
            ON CONFLICT (key) DO NOTHING
        """), {"k": key, "v": value_json, "u": admin_id})


async def _seed_catalog(session: AsyncSession) -> None:
    for code, name in CATEGORIES:
        await session.execute(text("""
            INSERT INTO biller_categories (code, name)
            VALUES (:c, :n)
            ON CONFLICT (code) DO NOTHING
        """), {"c": code, "n": name})

    for code, name, category_code in BILLERS:
        await session.execute(text("""
            INSERT INTO billers (category_id, code, name)
            SELECT c.id, :code, :name
            FROM biller_categories c WHERE c.code = :cat
            ON CONFLICT (code) DO NOTHING
        """), {"code": code, "name": name, "cat": category_code})

    for biller_code, code, name, min_amt, max_amt, fields in SERVICES:
        service_id = (await session.execute(text("""
            INSERT INTO biller_services (biller_id, code, name, min_amount, max_amount)
            SELECT b.id, :code, :name, :mn, :mx
            FROM billers b WHERE b.code = :bc
            ON CONFLICT (biller_id, code) DO NOTHING
            RETURNING id
        """), {
            "code": code, "name": name, "mn": min_amt, "mx": max_amt,
            "bc": biller_code,
        })).scalar_one_or_none()

        if service_id is None:
            service_id = (await session.execute(text("""
                SELECT s.id FROM biller_services s
                JOIN billers b ON s.biller_id = b.id
                WHERE b.code = :bc AND s.code = :sc
            """), {"bc": biller_code, "sc": code})).scalar_one()

        for i, (fname, flabel, ftype, freq) in enumerate(fields):
            await session.execute(text("""
                INSERT INTO biller_service_fields
                    (service_id, name, label, field_type, is_required, display_order)
                VALUES (:s, :n, :l, :t, :r, :o)
                ON CONFLICT (service_id, name) DO NOTHING
            """), {
                "s": service_id, "n": fname, "l": flabel,
                "t": ftype, "r": freq, "o": i,
            })


async def _seed_topup_ledger(session: AsyncSession) -> None:
    for phone, amount in INITIAL_BALANCES:
        wallet_id = (await session.execute(text("""
            SELECT w.id FROM wallets w
            JOIN users u ON w.user_id = u.id
            WHERE u.phone = :p
        """), {"p": phone})).scalar_one()

        ref = _fixed_ref(f"seed:topup:{phone}:{amount}")
        await session.execute(text("""
            INSERT INTO ledger_entries
                (wallet_id, bucket, signed_amount, entry_type, payment_ref, created_at)
            VALUES (:w, 'available', :a, 'topup', :r, :ts)
            ON CONFLICT (wallet_id, payment_ref, entry_type, bucket) DO NOTHING
        """), {
            "w": wallet_id, "a": amount, "r": str(ref),
            "ts": SEED_CREATED_AT,
        })


async def _seed_topup_requests(session: AsyncSession) -> None:
    for phone, amount, card_last4 in TOPUP_DEMO:
        wallet_id = (await session.execute(text("""
            SELECT w.id FROM wallets w
            JOIN users u ON w.user_id = u.id
            WHERE u.phone = :p
        """), {"p": phone})).scalar_one()

        customer_id = (await session.execute(text(
            "SELECT id FROM users WHERE phone = :p"
        ), {"p": phone})).scalar_one()

        ref = _fixed_ref(f"seed:topup:{phone}:{amount}")

        entry_id = (await session.execute(text("""
            SELECT id FROM ledger_entries
            WHERE wallet_id = :w AND payment_ref = :r
              AND entry_type = 'topup' AND bucket = 'available'
        """), {"w": wallet_id, "r": str(ref)})).scalar_one()

        await session.execute(text("""
            INSERT INTO topup_requests
                (wallet_id, customer_id, method, amount, card_last4, agent_id,
                 status, ledger_entry_id)
            VALUES (:w, :c, 'card', :a, :l4, NULL, 'success', :lei)
            ON CONFLICT (ledger_entry_id) DO NOTHING
        """), {
            "w": wallet_id, "c": customer_id, "a": amount,
            "l4": card_last4, "lei": entry_id,
        })


async def _seed_demo_refunds(session: AsyncSession) -> None:
    sara_id = (await session.execute(text(
        "SELECT id FROM users WHERE phone = '+201000000001'"
    ))).scalar_one()
    support_id = (await session.execute(text(
        "SELECT id FROM users WHERE phone = '+201000000003'"
    ))).scalar_one()
    sara_wallet_id = (await session.execute(text(
        "SELECT id FROM wallets WHERE user_id = :u"
    ), {"u": sara_id})).scalar_one()

    # --- 1) pending refund ---
    pending_ref = _fixed_ref("seed:refund:pending")
    exists = (await session.execute(text("""
        SELECT 1 FROM refund_requests WHERE payment_ref = :r
    """), {"r": str(pending_ref)})).scalar_one_or_none()
    if exists is None:
        await session.execute(text("""
            INSERT INTO refund_requests
                (payment_ref, wallet_id, requested_by, amount, reason, status)
            VALUES (:pr, :w, :u, 50.00, 'Paid wrong bill', 'pending')
        """), {"pr": str(pending_ref), "w": sara_wallet_id, "u": sara_id})

    # --- 2) processed refund (with credit) ---
    processed_ref = _fixed_ref("seed:refund:processed")
    exists = (await session.execute(text("""
        SELECT 1 FROM refund_requests WHERE payment_ref = :r
    """), {"r": str(processed_ref)})).scalar_one_or_none()
    if exists is not None:
        return

    entry_id = (await session.execute(text("""
        INSERT INTO ledger_entries
            (wallet_id, bucket, signed_amount, entry_type, payment_ref, created_at)
        VALUES (:w, 'available', 100.00, 'refund', :r, :ts)
        ON CONFLICT (wallet_id, payment_ref, entry_type, bucket) DO NOTHING
        RETURNING id
    """), {
        "w": sara_wallet_id, "r": str(processed_ref), "ts": SEED_CREATED_AT,
    })).scalar_one_or_none()

    if entry_id is None:
        entry_id = (await session.execute(text("""
            SELECT id FROM ledger_entries
            WHERE wallet_id = :w AND payment_ref = :r
              AND entry_type = 'refund'
        """), {"w": sara_wallet_id, "r": str(processed_ref)})).scalar_one()

    await session.execute(text("""
        INSERT INTO refund_requests
            (payment_ref, wallet_id, requested_by, amount, reason, status,
             reviewed_by, reviewed_at, refund_ledger_entry_id)
        VALUES (:pr, :w, :u, 100.00, 'Duplicate payment', 'processed',
                :rev, :rat, :lei)
    """), {
        "pr": str(processed_ref), "w": sara_wallet_id, "u": sara_id,
        "rev": support_id,
        "rat": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "lei": entry_id,
    })


# --- orchestrator ----------------------------------------------------------

async def seed_all(session_factory: async_sessionmaker) -> None:
    """Run the full seed atomically. Idempotent."""
    async with session_factory() as session, session.begin():
        await _seed_users(session)
        await _set_actor_admin(session)
        await _seed_config(session)
        await _seed_catalog(session)
        await _seed_topup_ledger(session)
        await _seed_topup_requests(session)
        await _seed_demo_refunds(session)


# --- CLI -------------------------------------------------------------------

async def _cli() -> None:
    url = os.environ.get(
        "PAYLINK_DB_URL",
        "postgresql+asyncpg://paylink:paylink@localhost:5432/paylink",
    )
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        await seed_all(factory)
        print("Seed complete.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_cli())
