#!/usr/bin/env bash
# Create .env.staging from the template with fresh random secrets.
# Usage: ./infra/scripts/init-staging-env.sh staging.example.com
# Prints no secret values, and never overwrites an existing file.
set -euo pipefail
cd "$(dirname "$0")/../.."

DOMAIN="${1:?Usage: $0 <staging-domain>, for example staging.example.com}"
OUT=".env.staging"
[[ "${DOMAIN}" =~ ^[a-z0-9.-]+\.[a-z]{2,}$ ]] || { echo "Not a domain name: ${DOMAIN}" >&2; exit 2; }
[[ ! -e "${OUT}" ]] || { echo "${OUT} already exists; not touching it." >&2; exit 1; }

umask 077
rand() { openssl rand -hex 32; }
DB_PASSWORD="$(rand)"
sed \
  -e "s|CHANGE_ME_STRONG_DB_PASSWORD|${DB_PASSWORD}|g" \
  -e "s|^ENV=.*|ENV=staging|" \
  -e "s|^JWT_SECRET=.*|JWT_SECRET=$(rand)|" \
  -e "s|^SESSION_SECRET=.*|SESSION_SECRET=$(rand)|" \
  -e "s|^GITHUB_WEBHOOK_SECRET=.*|GITHUB_WEBHOOK_SECRET=$(rand)|" \
  -e "s|^# ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$(openssl rand -base64 32 | tr '+/' '-_')|" \
  -e "s|^API_BASE_URL=.*|API_BASE_URL=https://api.${DOMAIN}|" \
  -e "s|^WEB_BASE_URL=.*|WEB_BASE_URL=https://app.${DOMAIN}|" \
  -e "s|^ADMIN_BASE_URL=.*|ADMIN_BASE_URL=https://admin.${DOMAIN}|" \
  -e "s|^MARKETING_BASE_URL=.*|MARKETING_BASE_URL=https://${DOMAIN}|" \
  .env.production.example > "${OUT}"
echo "APP_ENV_FILE=.env.staging" >> "${OUT}"

echo "Created ${OUT} (readable only by you). Still to fill in:"
grep -E '=.*CHANGE_ME|^[A-Z_]+=$' "${OUT}" | cut -d= -f1 | sed 's/^/  /'
