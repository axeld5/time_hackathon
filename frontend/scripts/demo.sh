#!/usr/bin/env bash
# Flash demo of the mockups: frees the port, rebuilds with demo data, serves, checks every route.
#
#   npm run demo                    rebuild (~30 s) then serve on :3077
#   npm run demo -- --fast          reuse the last demo build if there is one (~3 s)
#   npm run demo -- --port 4000     another port
#   npm run demo -- --check         only check that a running demo answers on every route
#
# Demo data is forced (NEXT_PUBLIC_USE_MOCKS=1): no backend, no API key, works offline
# (except the map tiles on /suppliers). Ctrl+C stops the server.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT=3077
FAST=0
CHECK_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    -p | --port) PORT="$2"; shift 2 ;;
    --fast) FAST=1; shift ;;
    --check) CHECK_ONLY=1; shift ;;
    -h | --help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
done

URL="http://localhost:$PORT"
ROUTES="/ /how-it-works /control-tower /overview /procurement /procurement/hazelnuts /suppliers /backtest /experiments"

check() {
  local fail=0 code
  for r in $ROUTES; do
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$URL$r" || true)
    printf '  %s  %s\n' "${code:-000}" "$r"
    [ "$code" = "200" ] || fail=1
  done
  return $fail
}

if [ "$CHECK_ONLY" = 1 ]; then
  echo "Checking $URL"
  if check; then echo "OK: $URL/control-tower"; else echo "Some routes fail: relaunch with 'npm run demo'." >&2; exit 1; fi
  exit 0
fi

# 1. Free the port: whatever still listens there (old server, crashed dev server) is stopped.
listeners() { lsof -ti "tcp:$PORT" -sTCP:LISTEN 2>/dev/null || fuser -n tcp "$PORT" 2>/dev/null || true; }
pids=$(listeners | tr -s ' \n' ' ' | sed 's/^ *//; s/ *$//')
if [ -n "$pids" ]; then
  echo "Port $PORT is busy (pid $pids): stopping it."
  kill $pids 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -z "$(listeners)" ] && break; sleep 0.5; done
  [ -z "$(listeners)" ] || { echo "Still busy: force stop."; kill -9 $(listeners) 2>/dev/null || true; sleep 0.5; }
fi

# 2. Dependencies.
[ -d node_modules ] || { echo "Installing dependencies…"; npm ci; }

# 3. Build with demo data (NEXT_PUBLIC_* values are baked in at build time).
export NEXT_PUBLIC_USE_MOCKS=1
if [ "$FAST" = 1 ] && [ -f .next/BUILD_ID ] && [ "$(cat .next/.demo-build 2>/dev/null)" = "$(cat .next/BUILD_ID)" ]; then
  echo "Reusing the last demo build."
else
  echo "Building with demo data…"
  rm -rf .next
  npx next build
  cp .next/BUILD_ID .next/.demo-build
fi

# 4. Serve, wait until it answers, check every route.
npx next start -p "$PORT" &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' INT TERM EXIT
for _ in $(seq 1 40); do
  curl -s -o /dev/null --max-time 2 "$URL/control-tower" && break
  kill -0 "$SERVER" 2>/dev/null || { echo "The server stopped while starting (see the log above)." >&2; exit 1; }
  sleep 0.5
done
echo
if check; then
  echo
  echo "Demo ready:  $URL/control-tower    (Ctrl+C to stop)"
else
  echo "Some routes fail: see the log above, or relaunch with 'npm run demo'." >&2
fi
wait "$SERVER"
