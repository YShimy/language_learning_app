#!/usr/bin/env bash
# Smoke test: the three auth cases plus /healthz.
# Usage:  CONNECTOR_API_KEY=... ./smoke.sh https://<your-service>.onrender.com
#   (or)  CONNECTOR_API_KEY=... ./smoke.sh http://localhost:8000
set -uo pipefail

BASE="${1:?usage: smoke.sh <base-url>}"
: "${CONNECTOR_API_KEY:?set CONNECTOR_API_KEY in your shell first}"

PING='{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"ping","arguments":{}}}'
HDRS=(-H "content-type: application/json" -H "accept: application/json, text/event-stream")
fail=0

check() {  # check <label> <expected-status> <curl args...>
  local label="$1" want="$2"; shift 2
  local got
  got=$(curl -s -o /dev/null -w '%{http_code}' --max-time 90 "$@")
  if [[ "$got" == "$want" ]]; then echo "PASS  $label ($got)"; else echo "FAIL  $label (want $want, got $got)"; fail=1; fi
}

check "healthz is open"        200 "$BASE/healthz"
check "no key is rejected"     401 -X POST "$BASE/mcp/" "${HDRS[@]}" -d "$PING"
check "wrong key is rejected"  401 -X POST "$BASE/mcp/" "${HDRS[@]}" -H "authorization: Bearer not-the-key" -d "$PING"
check "right key is accepted"  200 -X POST "$BASE/mcp/" "${HDRS[@]}" -H "authorization: Bearer $CONNECTOR_API_KEY" -d "$PING"
check "no-slash /mcp works"    200 -X POST "$BASE/mcp" "${HDRS[@]}" -H "authorization: Bearer $CONNECTOR_API_KEY" -d "$PING"
check "no OAuth advertised"    404 "$BASE/.well-known/oauth-authorization-server"

exit $fail
