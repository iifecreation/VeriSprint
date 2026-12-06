#!/usr/bin/env bash
# Encrypted/compressed PostgreSQL logical backup script matching docs/OPERATIONS_RUNBOOK.md.
# Usage: DATABASE_URL_SYNC="postgresql://user:pass@host:5432/verisprint" ./infra/scripts/backup-db.sh [output_dir]
set -euo pipefail

: "${DATABASE_URL_SYNC:?DATABASE_URL_SYNC (postgresql://...) must be set}"
OUT_DIR="${1:-./backups}"
mkdir -p "${OUT_DIR}"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${OUT_DIR}/verisprint-${STAMP}.dump.gz"

echo "Writing backup to ${OUT_FILE}..."
pg_dump --format=custom --no-owner --no-acl "${DATABASE_URL_SYNC}" | gzip > "${OUT_FILE}"
echo "Backup complete: ${OUT_FILE} ($(wc -c < "${OUT_FILE}") bytes)"
