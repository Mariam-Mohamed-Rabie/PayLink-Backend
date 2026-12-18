#!/usr/bin/env bash
# Rolls the API back to the previous image saved by scripts/deploy.sh.
# Usage: bash scripts/rollback.sh            (previous deploy)
#        bash scripts/rollback.sh <version>  (any earlier build: the 12-character commit id)
# Only the "app" container is replaced. The database and the mock billers keep running.
# Database migrations are NOT undone (see docs/deployment.md).
set -euo pipefail
cd "$(dirname "$0")/.."

APP_IMAGE="paylink-app"
TARGET="${1:-previous}"

if ! docker image inspect "$APP_IMAGE:$TARGET" >/dev/null 2>&1; then
  echo "Image $APP_IMAGE:$TARGET does not exist. Available:"
  docker image ls "$APP_IMAGE" --format '  {{.Tag}}  ({{.CreatedSince}})'
  exit 1
fi

echo "Rolling back app to $APP_IMAGE:$TARGET ..."
docker tag "$APP_IMAGE:$TARGET" "$APP_IMAGE:current"
docker compose up -d --no-build --force-recreate --wait --wait-timeout 120 app
bash scripts/healthcheck.sh
echo "Rollback to $TARGET done."