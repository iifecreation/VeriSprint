#!/usr/bin/env bash
# Check a deployed staging stack from the outside. Read-only.
# Usage: ./infra/scripts/staging-smoke.sh staging.example.com [extra curl args...]
set -uo pipefail
DOMAIN="${1:?Usage: $0 <staging-domain> [curl args]}"; shift
fail=0

check() { # name, expected status, url, extra curl args
  local name="$1" want="$2" url="$3"; shift 3
  local got
  got="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 20 "$@" "${url}" 2>/dev/null)" || got="no answer"
  if [[ "${got}" == "${want}" ]]; then echo "ok    ${name}"; else echo "FAIL  ${name}: expected ${want}, got ${got}"; fail=1; fi
}

API="https://api.${DOMAIN}"
check "API is up"                          200 "${API}/health" "$@"
check "API reaches database and Redis"     200 "${API}/health/ready" "$@"
check "API docs are not public"            404 "${API}/docs" "$@"
check "signed-out request is refused"      401 "${API}/auth/me" "$@"
check "unsigned GitHub webhook is refused" 401 "${API}/github/webhook" -X POST -d '{}' "$@"
check "web app sign-in page"               200 "https://app.${DOMAIN}/login" "$@"
check "operator console sign-in page"      200 "https://admin.${DOMAIN}/login" "$@"
check "marketing site"                     200 "https://${DOMAIN}/" "$@"
exit "${fail}"
