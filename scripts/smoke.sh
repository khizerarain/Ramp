#!/usr/bin/env bash
# End-to-end check of a running stack. No LLM key needed. Run after `make seed`.
set -euo pipefail
API=${API:-http://localhost:8000}
IDP=${IDP:-http://localhost:8100}
: "${WEBHOOK_SECRET:?export WEBHOOK_SECRET (same value as in .env)}"

echo "1. health";            curl -fsS "$API/health"; echo
ts=$(date +%s)
body="{\"external_id\":\"SMOKE-$ts\",\"account_email\":\"omar@example.com\",\"sender_email\":\"omar@example.com\",\"subject\":\"Smoke test $ts\",\"body\":\"Automated smoke test\"}"
sig=$(printf '%s.%s' "$ts" "$body" | openssl dgst -sha256 -hmac "$WEBHOOK_SECRET" | sed 's/^.* //')

echo "2. signed webhook"
curl -fsS -X POST "$API/webhooks/tickets" -H "Content-Type: application/json" \
  -H "X-Timestamp: $ts" -H "X-Signature: sha256=$sig" --data-binary "$body"; echo

echo "3. bad signature is rejected"
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$API/webhooks/tickets" \
  -H "Content-Type: application/json" -H "X-Timestamp: $ts" \
  -H "X-Signature: sha256=bad" --data-binary "$body")
[ "$code" = "401" ] || { echo "expected 401, got $code"; exit 1; }

echo "4. anonymous access is rejected"
code=$(curl -s -o /dev/null -w '%{http_code}' "$API/api/tickets")
[ "$code" = "401" ] || { echo "expected 401, got $code"; exit 1; }

echo "5. login, then the ticket is visible"
token=$(curl -fsS -X POST "$API/api/auth/login" -H "Content-Type: application/json" \
  -d '{"username":"james","password":"demo-password"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
curl -fsS "$API/api/tickets" -H "Authorization: Bearer $token" | grep -q "Smoke test $ts"

echo "6. identity provider reachable"; curl -fsS "$IDP/admin/state" > /dev/null
echo "SMOKE OK"
