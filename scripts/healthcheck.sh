#!/usr/bin/env bash
# Checks that the whole PayLink stack answers. Exit 0 = healthy, 1 = something is down.
# Needs: curl.   Usage: bash scripts/healthcheck.sh
# Optional: APP_URL, ELECTROCO_URL, AQUACO_URL, TOPUPNET_URL, HEALTH_ATTEMPTS (default 30, 2 s apart).
set -uo pipefail

APP_URL="${APP_URL:-http://localhost:8000}"
ELECTROCO_URL="${ELECTROCO_URL:-http://localhost:8001}"
AQUACO_URL="${AQUACO_URL:-http://localhost:8002}"
TOPUPNET_URL="${TOPUPNET_URL:-http://localhost:8003}"
ATTEMPTS="${HEALTH_ATTEMPTS:-30}"

failed=0

check() {
  local name="$1" url="$2" i
  for ((i = 1; i <= ATTEMPTS; i++)); do
    if curl -fsS --max-time 3 -o /dev/null "$url"; then
      echo "OK    $name  ($url)"
      return 0
    fi
    sleep 2
  done
  echo "FAIL  $name  ($url) did not answer 2xx after $ATTEMPTS attempts"
  failed=1
}

check "api health"       "$APP_URL/health"
check "api openapi"      "$APP_URL/openapi.json"
check "mock electroco"   "$ELECTROCO_URL/health"
check "mock aquaco"      "$AQUACO_URL/health"
check "mock topupnet"    "$TOPUPNET_URL/health"

if [ "$failed" -ne 0 ]; then
  echo "Stack is NOT healthy."
  exit 1
fi
echo "Stack is healthy."