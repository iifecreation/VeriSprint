#!/usr/bin/env bash
# PostgreSQL restoration verification script matching docs/OPERATIONS_RUNBOOK.md.
# Usage: STAGING_DB_URL="postgresql://user:pass@host:5432/verisprint_staging" ./infra/scripts/restore-db.sh path/to/verisprint-YYYYMMDDTHHMMSSZ.dump.gz
set -euo pipefail

: "${STAGING_DB_URL:?STAGING_DB_URL (postgresql://...) must be set}"
DUMP_FILE="${1:?Usage: restore-db.sh <backup.dump.gz>}"

if [[ ! -f "${DUMP_FILE}" ]]; then
  echo "Backup file not found: ${DUMP_FILE}" >&2
  exit 1
fi

echo "Restoring ${DUMP_FILE} into target database..."
gunzip -c "${DUMP_FILE}" | pg_restore --clean --if-exists --no-owner --no-acl --dbname="${STAGING_DB_URL}"

echo "Verifying row counts across core tables..."
psql "${STAGING_DB_URL}" -v ON_ERROR_STOP=1 -c "
SELECT
  (SELECT count(*) FROM workspaces) AS workspaces,
  (SELECT count(*) FROM users) AS users,
  (SELECT count(*) FROM commits) AS commits,
  (SELECT count(*) FROM evidence_items) AS evidence_items,
  (SELECT count(*) FROM subscriptions) AS subscriptions;
"
echo "Restore & verification complete. Remember to run: alembic upgrade head"
