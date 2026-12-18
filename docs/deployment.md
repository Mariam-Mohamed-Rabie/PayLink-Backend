# Local deployment, health check and rollback

## What runs

`docker compose` starts five containers: `db` (PostgreSQL 16), `app` (FastAPI, port 8000),
and the mock billers `mock-electroco` (8001), `mock-aquaco` (8002), `mock-topupnet` (8003).

## Run it (any machine with Docker)

```bash
cp .env.example .env
docker compose up --build
```

Optional demo data: `docker compose run --rm seed`.

## Pipeline (`.github/workflows/ci.yml`)

| Job | Runs on | What it does |
|---|---|---|
| `test` | every push and PR to main | compile, `ruff`, unit + integration tests (real PostgreSQL service), coverage of `paylink` and `app` (fails under 70%), uploads `coverage.xml` |
| `stack` | after `test` | builds all images, starts the full stack on a clean runner, runs `scripts/healthcheck.sh` |
| `deploy` | after `stack`, **only push to `main`** | self-hosted runner: `scripts/deploy.sh` |

## One-time setup of the deploy machine

1. Install Docker (with Compose v2), `curl` and `git` on the team laptop. On Windows use Git Bash.
2. GitHub repository, Settings, Actions, Runners, New self-hosted runner. Follow the steps shown and
   add the label `paylink` when asked for labels. Start it with `run.sh` / `run.cmd`.
3. Settings, Secrets and variables, Actions, add four repository secrets:
   `POSTGRES_PASSWORD`, `PAYLINK_JWT_SECRET`, `PAYLINK_ELECTROCO_SIGNING_SECRET`, `PAYLINK_TOPUPNET_CALLBACK_SECRET`.

## Health check

`bash scripts/healthcheck.sh` calls `GET /health` and `GET /openapi.json` on the API and `GET /health` on
each mock. It retries for about a minute and exits 1 if anything stays down.
Each container also has a Docker `HEALTHCHECK`, and `docker compose up --wait` waits for them.

Limit: the API `/health` is a liveness check. It does not test the database connection.

## Rollback

`scripts/deploy.sh` keeps the running API image as `paylink-app:previous` before building the new one,
and tags every build as `paylink-app:<12-char commit id>`.

* **Automatic:** if the new stack is not healthy, `deploy.sh` runs the rollback and exits 1 (the pipeline is red).
* **Manual, previous version:** `bash scripts/rollback.sh`
* **Manual, a specific version:** `docker image ls paylink-app` then `bash scripts/rollback.sh <commit-id>`

Only the `app` container is replaced; the database and mocks keep running.

## Known limits

* Migrations in `/migrations` run only when the database volume is **empty** (first start). A new
  migration file is not applied to an existing volume, and rollback does not undo migrations.
  Until a migration runner exists, apply new migrations by hand or recreate the volume
  (`docker compose down -v` deletes all data).
* Rollback of a release that needed a new migration is unsafe unless the migration is backward compatible.
* Not verified yet: the full run on GitHub Actions and on the self-hosted runner.