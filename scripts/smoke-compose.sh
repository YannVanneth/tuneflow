#!/usr/bin/env bash
# Smoke test for the docker compose stack: it must start with zero env config
# (no .env, no env_file:, no ${VAR}), serve the setup status through the web
# proxy, and survive an API restart. Volumes are kept; the stack is stopped on exit.
set -euo pipefail
cd "$(dirname "$0")/.."

URL="http://localhost:3000/api/setup/status"

cleanup() { docker compose down >/dev/null 2>&1 || true; }
trap cleanup EXIT

fail() { echo "SMOKE FAIL: $*" >&2; docker compose ps >&2 || true; docker compose logs --tail 40 >&2 || true; exit 1; }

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

[[ -f docker-compose.yml ]] || fail "docker-compose.yml is missing"

echo "== zero env config"
if docker compose config | grep -E 'env_file|\$\{'; then fail "compose uses env_file or \${VAR}"; fi
if grep -nE 'env_file|\$\{' docker-compose.yml docker-compose.demo.yml; then fail "a compose file uses env_file or \${VAR}"; fi
if ls -a | grep -x .env; then fail "a .env file exists"; fi

echo "== docker compose up -d --build"
docker compose up -d --build

echo "== waiting for $URL"
# A fresh volume says needs_admin:true; a reused volume may already have an admin.
body=$(wait_for 120 '"needs_admin":') || fail "setup status not reachable through the web proxy within 120 s"
echo "$body"
if ! grep -q '"needs_admin":true' <<<"$body"; then
  echo "note: volume already has an admin (needs_admin:false), reused from an earlier run"
fi

echo "== restart api"
docker compose restart api
wait_for 60 '"needs_admin":' >/dev/null || fail "setup status not OK after restarting api"

echo "== worker is running"
[[ "$(docker compose ps --status running --services | grep -cx worker)" == 1 ]] || fail "worker is not running"

echo "SMOKE OK"
