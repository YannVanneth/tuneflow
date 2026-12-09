#!/usr/bin/env bash
# Smoke test for the all-in-one image: one container, one /data volume, no env vars.
# It builds the image, waits for the setup status through the web proxy, creates the
# first admin, restarts the container and checks the admin survived (Postgres data and
# instance.key both live in /data). The container and volume are removed on exit.
set -euo pipefail
cd "$(dirname "$0")/.."

IMAGE="tuneflow:dev"
NAME="tf-smoke"
VOLUME="tf-smoke-data"
BASE="http://localhost:3300"
URL="$BASE/api/setup/status"

cleanup() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker volume rm "$VOLUME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

fail() { echo "SMOKE FAIL: $*" >&2; docker logs --tail 60 "$NAME" >&2 || true; exit 1; }

wait_for() { # wait_for <seconds> <grep pattern>
  local deadline=$((SECONDS + $1)) body
  while ((SECONDS < deadline)); do
    if body=$(curl -fsS "$URL" 2>/dev/null) && grep -q "$2" <<<"$body"; then
      echo "$body"; return 0
    fi
    sleep 2
  done
  return 1
}

cleanup # start from a fresh container and volume

echo "== docker build -f docker/allinone.Dockerfile -t $IMAGE ."
docker build -f docker/allinone.Dockerfile -t "$IMAGE" .

echo "== docker run (no env vars, one volume)"
docker run -d --name "$NAME" -p 3300:3000 -v "$VOLUME":/data "$IMAGE" >/dev/null

echo "== waiting for $URL"
wait_for 180 '"needs_admin":true' || fail "setup status did not say needs_admin:true within 180 s"

echo "== create the first admin"
code=$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$BASE/api/setup/admin" \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","name":"Smoke Admin","password":"smoke-test-pass"}')
[[ "$code" == 201 ]] || fail "POST /api/setup/admin returned $code, expected 201"

echo "== restart the container"
docker restart "$NAME" >/dev/null
wait_for 180 '"needs_admin":false' || fail "admin was lost after restart (needs_admin is not false)"

echo "== every service is up"
for svc in postgres redis api worker web tunnel; do
  docker exec "$NAME" /command/s6-svstat "/run/service/$svc" | grep -q '^up' \
    || fail "service $svc is not running"
done
docker exec "$NAME" test -f /data/instance.key || fail "/data/instance.key is missing"
docker exec "$NAME" test -f /data/pg/PG_VERSION || fail "Postgres data is not in /data/pg"

echo "SMOKE OK"
