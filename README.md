# PayLink Backend

PayLink is a bill-payment and digital-wallet backend. Customers top up a wallet and pay utility bills
(electricity, water, mobile top-up) without visiting the utility office. PayLink talks to several billers
that use different protocols, records every money movement on a ledger, and treats an unclear payment result
as "unknown" instead of guessing, so a customer is never charged twice or refunded for a payment the biller took.

Built for the PayLink year-work project, Phase 2.

## Contents

1. [Tech stack](#tech-stack)
2. [Quick start](#quick-start)
3. [Demo walkthrough](#demo-walkthrough)
4. [Configuration](#configuration)
5. [Project structure](#project-structure)
6. [Modules](#modules)
7. [API overview](#api-overview)
8. [Biller integration](#biller-integration)
9. [Testing](#testing)
10. [CI/CD and deployment](#cicd-and-deployment)
11. [Documentation index](#documentation-index)
12. [Known limitations](#known-limitations)

## Tech stack

| Area | Choice |
|---|---|
| Language | Python 3.12 |
| API | FastAPI, OpenAPI docs at `/docs` |
| Database | PostgreSQL 16, SQLAlchemy (async) with asyncpg, SQL migrations in `migrations/` |
| Validation and settings | Pydantic, pydantic-settings (environment prefix `PAYLINK_`) |
| Auth | JWT (PyJWT), bcrypt password hashing |
| HTTP client | httpx |
| Tests | pytest, pytest-asyncio, pytest-cov |
| Lint | ruff (rules E, F, W, I, line length 120) |
| Packaging and delivery | Docker, Docker Compose, GitHub Actions |

Money is always `Decimal` in EGP, never `float`. In the API it travels as a JSON string (`"352.50"`).

## Quick start

You need Docker with Compose v2.

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose run --rm seed
```

On Windows PowerShell use `Copy-Item .env.example .env` for the first command.

The first start builds the images, creates the database from `migrations/`, and starts five containers:

| Container | What it is | URL |
|---|---|---|
| `paylink_app` | the PayLink API | http://localhost:8000 (docs: `/docs`, health: `/health`) |
| `paylink_db` | PostgreSQL 16 | `localhost:5432` |
| `paylink_mock_electroco` | mock ElectroCo biller | http://localhost:8001 |
| `paylink_mock_aquaco` | mock AquaCo biller | http://localhost:8002 |
| `paylink_mock_topupnet` | mock TopUpNet biller | http://localhost:8003 |

`docker compose run --rm seed` loads demo data (safe to run more than once).

Check that everything answers (needs `bash` and `curl`; on Windows use Git Bash):

```bash
bash scripts/healthcheck.sh
```

Stop the stack with `docker compose down`. Add `-v` only if you also want to delete the database data.

### Run without Docker

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
export PAYLINK_DB_URL=postgresql+asyncpg://USER:PASSWORD@localhost:5432/DBNAME
uvicorn paylink.app:app --reload
```

The database must already contain the schema from `migrations/`.

## Demo walkthrough

After the quick start, open http://localhost:8000/docs.

1. `POST /auth/login` with `{"phone": "+201000000005", "password": "Test1234"}`, copy `access_token`, click
   **Authorize** and paste it. (Demo password from the seed data only.)
2. `GET /wallets/me` shows the starting balance (1500.00).
3. **Successful payment:** `POST /api/v1/payments`

   ```json
   {"service_id": 1, "amount": "100.00", "idempotency_key": "demo-success-1",
    "input_data": {"meter_number": "123456"}}
   ```

   Result: `Completed`, fee `2.50`, total `102.50`.
4. **Refused payment, money returned:** same request with a new `idempotency_key` and `"meter_number": "999999"`.
   Result: `Refunded` with the biller's reason. The wallet balance is unchanged.
5. **Unclear result, money kept held:** meter `500500` gives `Unknown`. The held amount shows in `GET /wallets/me`.

Use a new `idempotency_key` for every request, and do not send more than about 4 payments per minute (a velocity
rule blocks the account for 10 minutes after 5).

## Configuration

Everything comes from environment variables. Copy `.env.example` to `.env` for local use. Never commit `.env`
or real secrets.

| Variable | Purpose | Notes |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | database created by Compose | password is required |
| `PAYLINK_DB_URL` | database URL used by the API | Compose builds it from the three values above |
| `PAYLINK_JWT_SECRET` | signs login tokens | required in Compose |
| `PAYLINK_ELECTROCO_BASE_URL` | ElectroCo endpoint | Compose points it at the mock |
| `PAYLINK_ELECTROCO_API_VERSION` | `v1` or `v2` | default `v1` |
| `PAYLINK_ELECTROCO_SIGNING_SECRET` | request signing key (v2) | shared with the mock, no default |
| `PAYLINK_AQUACO_BASE_URL` | AquaCo endpoint | Compose points it at the mock |
| `PAYLINK_TOPUPNET_BASE_URL` | TopUpNet endpoint | Compose points it at the mock |
| `PAYLINK_TOPUPNET_CALLBACK_URL` | URL TopUpNet calls back | `http://app:8000/integrations/topupnet/callback` in Compose |
| `PAYLINK_TOPUPNET_CALLBACK_SECRET` | secret TopUpNet sends in `X-Callback-Secret` | shared with the mock, no default |
| `PAYLINK_BILLER_TIMEOUT_SECONDS` | biller call timeout | default 10 |
| `PAYLINK_TEST_DB_ADMIN_URL` | PostgreSQL server used by the database tests | tests only |

## Project structure

```text
paylink/
  app.py                 FastAPI application, wires all routers
  config.py, db.py       settings and database engine
  accounts/              users, login, roles
  wallet/                wallets, balances, ledger
  biller/                biller catalogue (customer and admin APIs)
  topup/                 wallet top-up
  refund/                refund requests
  payments/              payment lifecycle, fees, fraud rules, state machine, callback handler
  notifications/         notifications on payment events
  reconciliation/        reconciliation of ledger and biller results
  integrations/          biller integration module (see below)
    interfaces/          the BillerAdapter contract
    adapters/            ElectroCo, AquaCo, TopUpNet
    schemas/             shared request/result types
    utils/               HTTP, XML, signing, currency helpers
    registry.py          biller code -> adapter
    api.py               TopUpNet callback route
app/                     older copy of the payment code, still used by some tests
mock_servers/            three mock billers (FastAPI) and their Dockerfile
migrations/              SQL schema migrations
db/seed/                 demo data loader
scripts/                 healthcheck, deploy, rollback, smoke test, OpenAPI export
tests/                   unit and integration tests
docs/                    requirements, design diagrams, deployment, prompt log
.github/workflows/       CI/CD pipeline
Dockerfile               API image
docker-compose.yml       full local stack
```

## Modules

| Module | What it does |
|---|---|
| Accounts | register, login, current user, block and unblock users |
| Wallet | wallets with available and held balance, ledger |
| Biller catalogue | categories, billers, services, admin management |
| Top-up and refunds | wallet top-up, refund requests and approval |
| Payments | payment state machine, fees, fraud rules, idempotency, retry of unknown payments |
| Biller integration | one adapter per biller, mock billers, callback route |
| Notifications and reconciliation | notifications on payment events, reconciliation |

## API overview

Interactive docs: http://localhost:8000/docs. The raw OpenAPI file is at `/openapi.json` and can be exported
with `python scripts/export_openapi.py`. Most endpoints need a bearer token from `POST /auth/login`.

| Group | Prefix |
|---|---|
| Authentication | `/auth` (`/register`, `/login`, `/me`) |
| Accounts | `/accounts` |
| Biller catalogue (customers) | `/billers` |
| Biller catalogue (admin) | `/admin/billers` |
| Wallets | `/wallets` |
| Payments | `/api/v1/payments` |
| Top-ups | `/topups` |
| Refunds | `/refunds` |
| Biller callback | `/integrations/topupnet/callback` (no bearer token, uses a shared secret) |
| Health | `/health` |

## Biller integration

The integration module lets the rest of PayLink talk to any biller in the same way. Payment processing asks
the registry for an adapter by biller code and calls `inquire`, `pay` or `query_status`. It never sees the
biller's protocol.

```text
PaymentService -> registry.get_adapter(code) -> Adapter -> utils (HTTP, XML, signing) -> biller
```

### Billers

| Biller | Protocol | Notes |
|---|---|---|
| ElectroCo | REST/JSON | `v1`: snake_case fields, amount as EGP text. `v2`: camelCase, amount in integer piasters, HMAC-SHA256 `X-Signature`. Chosen by `PAYLINK_ELECTROCO_API_VERSION`. |
| AquaCo | SOAP-style XML | one endpoint `POST /soap`, `SOAPAction` header, result codes 1001 to 1007 and 9000. DTDs and entities are rejected. |
| TopUpNet | async REST | `pay` returns `ACCEPTED`. The final result arrives later as a callback with an `X-Callback-Secret` header. Phone numbers must be Egyptian mobile numbers. |

The endpoint paths, field names, error codes and signing rule of each biller are **assumptions made by the
team**, because the project brief only describes behaviour. They are written down in
[`docs/integrations/biller-contracts.md`](docs/integrations/biller-contracts.md) and have only been tested
against the mock servers.

### Payment outcomes

Every adapter returns one of four outcomes:

| Outcome | Meaning | Money |
|---|---|---|
| `CONFIRMED` | the biller took the payment | held money is charged |
| `REFUSED` | the biller **provably** did not take the payment | held money is released |
| `ACCEPTED` | TopUpNet accepted it and will call back | stays held |
| `UNKNOWN` | we cannot be sure (timeout, network error, HTTP 5xx, bad reply, duplicate reference) | stays held |

The rule behind it: `REFUSED` frees the customer's money, so it is returned only when it is certain. Anything
uncertain is `UNKNOWN`. A biller call times out after 10 seconds (`PAYLINK_BILLER_TIMEOUT_SECONDS`).

### TopUpNet callback

`POST /integrations/topupnet/callback` checks the `X-Callback-Secret` header (constant-time comparison,
before the body is read), turns the body into a `PaymentResult`, and passes it to the handler registered in
`paylink/app.py`:

```python
set_payment_result_handler(apply_biller_callback)   # paylink/payments/callback.py
```

The handler finds the payment waiting at the biller and charges or releases the held money. A payment that is
no longer waiting (already finished, or an unknown reference) is left unchanged, so a duplicate callback does
nothing.

| Reply | When |
|---|---|
| 200 | result handed to the handler |
| 400 | malformed body |
| 401 | missing or wrong secret |
| 413 | body larger than 64 KB |
| 500 | the handler failed (TopUpNet may send the callback again) |
| 503 | secret not configured, or no handler registered (nothing is acknowledged) |

### Mock billers

The mocks have no dependency on PayLink code. Behaviour is chosen by the input value:

| Mock | Trigger | Result |
|---|---|---|
| ElectroCo (meter number) | `404404` / `000000` / `500500` / `999999` / anything else | not found / no bill / server error / declined / a 350.00 EGP bill |
| AquaCo (account number) | same values | same pattern, normal bill is 120.50; paying more than the bill returns code 1003 |
| TopUpNet | amounts 5.00 to 500.00 | callback behaviour set with `callback_mode`: `success`, `failed`, `duplicate_success`, `success_then_failed`, `none`, `bad_secret`, `malformed` |

Every mock also has:

| Endpoint | Purpose |
|---|---|
| `GET /health` | liveness |
| `POST /_mock/config` | `delay_seconds` and `mode` (`normal`, `unavailable`, `malformed`) |
| `POST /_mock/reset` | back to defaults |
| `GET /_mock/state` | inspect what the mock received |

TopUpNet also has `POST /_mock/callback/{reference}` to send a callback by hand. For example, a 12 second delay
on ElectroCo makes the adapter return `UNKNOWN` after 10 seconds.

### Add a new biller

1. Write an adapter in `paylink/integrations/adapters/` (extend `HttpBillerAdapter`, or implement `BillerAdapter`).
2. Add its base URL to `paylink/integrations/config.py`.
3. Register it with one line in `_FACTORIES` in `paylink/integrations/registry.py`.
4. Add a mock server and tests.

No other module has to change. A test (`test_registry.py`) proves it.

### Quick manual check

```bash
python -m scripts.smoke_billers
```

It starts the three mocks on ports 8001 to 8003 (stop the Compose stack first) and runs about 46 end-to-end
checks.

## Testing

```bash
python -m pytest tests/unit tests/integration/test_billers -q     # no database needed
python -m pytest                                                    # everything, needs PostgreSQL
```

- `tests/unit` runs without network or database (HTTP is replaced with `httpx.MockTransport`).
- `tests/integration/test_billers` starts the three real mock servers on free ports and checks the adapters
  and the callback route against them. It includes the 12 second timeout case and the duplicate callback case.
- Other integration tests need a PostgreSQL server. Set `PAYLINK_TEST_DB_ADMIN_URL`, for example
  `postgresql://postgres:postgres@localhost:5432/postgres`. Each test run creates and drops its own database.
- Some payment tests read the settings in `app/core/config.py`, which needs `DATABASE_URL`, `POSTGRES_DB`,
  `POSTGRES_USER` and `POSTGRES_PASSWORD` in the environment, and fails if a `.env` file contains other
  variables. If you run them locally, set those four variables and move your `.env` aside while testing.

Coverage:

```bash
python -m pytest --cov=paylink --cov=app --cov-report=term-missing --cov-fail-under=70
```

Lint:

```bash
ruff check app paylink tests db scripts mock_servers
```

## CI/CD and deployment

The workflow in `.github/workflows/ci.yml` runs three jobs:

| Job | When | What it does |
|---|---|---|
| `test` | every push and pull request to `main` | compile, `ruff`, all tests against a PostgreSQL service, coverage must be at least 70% |
| `stack` | after `test` | builds every image, starts the whole Compose stack on a clean runner, runs the health check |
| `deploy` | after `stack`, only on a push to `main` | runs `scripts/deploy.sh` on a self-hosted runner labelled `paylink` |

`scripts/deploy.sh` builds the images, starts the stack, checks health, and rolls back automatically if the
new version is not healthy. Manual rollback:

```bash
bash scripts/rollback.sh              # previous version
bash scripts/rollback.sh <commit-id>  # a specific earlier build
```

The deploy job needs a self-hosted runner and four repository secrets (`POSTGRES_PASSWORD`,
`PAYLINK_JWT_SECRET`, `PAYLINK_ELECTROCO_SIGNING_SECRET`, `PAYLINK_TOPUPNET_CALLBACK_SECRET`). Setup, rollback
details and limits are in [`docs/deployment.md`](docs/deployment.md).

## Documentation index

| File | Content |
|---|---|
| `docs/requirements.md` | problem summary, stakeholders, requirements |
| `docs/design/` | use case, domain class, ER, payment state and sequence diagrams |
| `docs/integrations/biller-contracts.md` | assumed contract of each biller |
| `docs/person1-interface.md` | interface between the wallet/biller modules and payment processing |
| `docs/deployment.md` | run, pipeline, health check, rollback |
| `docs/devops-verification.md` | clean-clone verification notes |
| `docs/prompt-log.md` | AI usage log |

## Known limitations

- Biller contracts are team assumptions, tested only against the mock servers.
- Adapters do not retry. A payment with an unclear result is returned as `UNKNOWN` and checked later with
  `query_status` by the payment module (1, 5 and 15 minute schedule).
- Payment code exists twice: `paylink/payments` (used by the API) and an older copy in `app/modules/payments`
  that some tests still import. The coverage of the live payment code is low.
- Migrations run only when the database volume is empty. There is no migration runner, a rollback does not
  undo migrations, and two files share the version number `V3` (they apply without error).
- `/health` only shows that the API process is up. It does not check the database.
- The `deploy` job and automatic rollback have not been run on a real self-hosted runner.
- The helper scripts in `scripts/*.sh` need `bash` (on Windows, Git Bash).
