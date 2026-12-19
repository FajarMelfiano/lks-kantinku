#!/usr/bin/env bash
# Smoke test used by the deploy pipeline: smoke-test.sh <rest-api-base-url>
set -euo pipefail
BASE="${1:?usage: smoke-test.sh <api-url>}"
for i in $(seq 1 10); do
  CODE=$(curl -s -o /tmp/health.json -w '%{http_code}' "$BASE/health" || true)
  if [ "$CODE" = "200" ]; then
    echo "health OK: $(cat /tmp/health.json)"
    break
  fi
  echo "attempt $i: /health returned $CODE, retrying in 6s"; sleep 6
done
[ "$CODE" = "200" ] || { echo "health check failed"; exit 1; }
COUNT=$(curl -fsS "$BASE/menus" | jq '.count')
[ "$COUNT" -ge 1 ] || { echo "no menu returned"; exit 1; }
echo "menus OK: $COUNT items"
CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/orders" -H 'Content-Type: application/json' -d '{}')
[ "$CODE" = "401" ] || { echo "POST /orders without token must return 401, got $CODE"; exit 1; }
echo "authorizer OK: anonymous POST /orders rejected"
