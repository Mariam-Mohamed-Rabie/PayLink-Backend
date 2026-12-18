# Person 1 module: Accounts, Wallet, Biller Catalog

What this module gives the rest of the system. Nothing here needs code from the payment, integration or notification modules.

## Run it

```bash
pip install -r requirements.txt
psql "$DB" -f migrations/V1__init.sql -f migrations/V2__topup_requests.sql
PAYLINK_DB_URL=postgresql+asyncpg://user:pass@localhost/paylink python -m db.seed.seed   # demo data
PAYLINK_DB_URL=... uvicorn paylink.app:app          # Swagger UI at /docs
python -m scripts.export_openapi                    # writes the OpenAPI file
pytest                                              # unit tests; integration tests need PostgreSQL
```

Demo logins (password `Test1234`): customer `+201000000001` (600.00 EGP), verified customer `+201000000005`, agent `+201000000002`, support `+201000000003`, admin `+201000000004`.

## In-process interface (for the payment module)

`paylink.wallet.service.WalletService(session)`, contract in `paylink/wallet/ports.py`.

| Method | Effect | Errors |
|---|---|---|
| `get_summary(wallet_id)` | `available_balance`, `held_balance`, `currency` | `WalletNotFound` |
| `hold(wallet_id, amount, payment_ref)` | available -> held | `InsufficientFunds`, `DuplicateOperation` |
| `release(...)` | held -> available (payment failed) | `HoldNotFound`, `HoldAmountMismatch`, `DuplicateOperation` |
| `charge(...)` | held -> spent (payment completed) | same as release |
| `credit_commission(...)` | credit an agent wallet | `DuplicateOperation` |

Rules: amounts are `Decimal` with at most 2 decimals, greater than 0. `payment_ref` is a UUID. A hold is settled once, in full. Each operation runs under a row lock, so simultaneous payments can never overdraw a wallet. The same `(wallet, payment_ref, operation)` twice raises `DuplicateOperation`, so retries cannot move money twice. If the session already has an open transaction, the operation joins it (savepoint) and the caller commits; otherwise it commits itself. Every ledger entry gets an `audit_log` row by a database trigger. Pass `actor_id` / `actor_role` to record who did it.

Catalog check for payments: `BillerCatalogService.validate_amount(service_id, amount)`.

Refunds read payments through `paylink/refund/ports.py::PaymentLookupPort` (`get(payment_ref) -> PaymentSnapshot | None`). The default is a stub that treats every payment as Completed for customer 1; override `paylink.refund.api._payment_port` with the real lookup when payments exist.

## HTTP endpoints (31)

`/auth` register, login, me. `/accounts/users/{id}/verify|block|unblock` (support, admin). `/wallets/me`, `/wallets/me/transactions`, `/wallets/users/{id}[/transactions]` (support, admin). `/billers`, `/billers/{id}`, `/billers/biller-categories`. `/admin/billers...` (admin, 6 write endpoints, audited). `/topups/card`, `/topups/agent-cash`, `/topups/mine`, `/topups/{id}`. `/refunds` request, mine, pending, get, approve, reject. `/health`.

Money-moving operations (hold, release, charge, commission) are deliberately not exposed over HTTP.
