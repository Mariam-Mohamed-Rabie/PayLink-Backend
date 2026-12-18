#!/usr/bin/env bash
# Deploys the full stack locally with docker compose, checks health, rolls back on failure.
# Run from anywhere:  bash scripts/deploy.sh
# Needs: docker (with compose v2), curl, and these variables in the environment or in .env:
#   POSTGRES_PASSWORD, PAYLINK_JWT_SECRET, PAYLINK_ELECTROCO_SIGNING_SECRET, PAYLINK_TOPUPNET_CALLBACK_SECRET
set -euo pipefail
cd "$(dirname "$0")/.."

APP_IMAGE="paylink-app"
SHA="${GITHUB_SHA:-$(git rev-parse HEAD 2>/dev/null || echo local)}"
VERSION="${SHA:0:12}"

# 1. Keep the image that is running now as "previous", so a failed deploy can go back to it.
had_previous=0
if docker image inspect "$APP_IMAGE:current" >/dev/null 2>&1; then
  docker tag "$APP_IMAGE:current" "$APP_IMAGE:previous"
  had_previous=1
  echo "Saved running image as $APP_IMAGE:previous"
fi

# 2. Build the new images. The app image is tagged "current" (what compose runs) and with the commit.
echo "Building images for $VERSION ..."
docker compose build
docker tag "$APP_IMAGE:current" "$APP_IMAGE:$VERSION"

# 3. Start the stack. --wait returns only when every service with a health check is healthy.
echo "Starting the stack ..."
if docker compose up -d --remove-orphans --wait --wait-timeout 180 && bash scripts/healthcheck.sh; then
  echo "Deploy of $VERSION succeeded."
  exit 0
fi

# 4. Failure: go back to the previous app image (the database and mocks are not touched).
echo "Deploy of $VERSION FAILED."
docker compose ps || true
docker compose logs --tail=50 app || true
if [ "$had_previous" -eq 1 ]; then
  echo "Rolling back to the previous app image ..."
  bash scripts/rollback.sh || true
else
  echo "No previous image exists (first deploy), nothing to roll back to."
fi
exit 1