# VeriSprint Operations Runbook

## 1. Recovery Objectives (RPO / RTO)
- **PostgreSQL RPO:** <= 1 hour (automated hourly WAL / snapshot shipping to encrypted object storage) or <= 24 hours on daily snapshot-only setups.
- **PostgreSQL RTO:** <= 30 minutes (restore snapshot + replay WAL onto clean `pgvector/pgvector:pg16` instance and run `alembic upgrade head`).
- **Redis (`arq` queue + rate-limit state):** Ephemeral; durable job intent lives in Postgres `outbox_events` (`status = 'pending'`), which `sweep_pending_outbox` flushes automatically after Redis recovers.
- **Raw Diff Object Storage (S3):** Versioned bucket with SSE-KMS enabled; lifecycle rules align with workspace erasure.

## 2. Backup & Restoration Drills

### Automated Backup (`pg_dump`)
```bash
pg_dump --format=custom --no-owner --no-acl "$DATABASE_URL_SYNC" \
  | gzip > "verisprint-$(date -u +%Y%m%dT%H%M%SZ).dump.gz"
```
Upload encrypted backups to a separate bucket/account with object lock where supported.

### Monthly Restoration Drill
1. Provision an isolated staging `pgvector/pgvector:pg16` database.
2. Restore the latest backup:
   ```bash
   gunzip -c verisprint-YYYYMMDDTHHMMSSZ.dump.gz | pg_restore --clean --if-exists --dbname="$STAGING_DB_URL"
   ```
3. Run `alembic current` and `alembic upgrade head`.
4. Verify table row counts (`workspaces`, `users`, `commits`, `evidence_items`, `subscriptions`) and run a read-only smoke query against `/health/ready`.
5. Record drill date, elapsed restore time, and any schema/permission discrepancies.

## 3. Data Retention & Workspace Erasure
- **Automated retention (`app/workers/retention.py::run_retention_cleanup`):**
  - Enqueued daily by `run_daily_maintenance`:
    - Resolved `contact_messages` older than **730 days (24 months)**.
    - Expired/revoked `refresh_tokens` older than **30 days**.
    - Dispatched `outbox_events` and processed `webhook_events` older than **90 days**.
- **On-demand workspace erasure (`erase_workspace_data`):**
  - Self-serve, workspace owner only: `POST /settings/workspace/erase` with the workspace name and password (GitHub/SSO accounts: a sign-in within 10 minutes)
  - Operator Console: `POST /admin/workspaces/{workspace_id}/erase` with the account login, password and MFA code
  - Deletes raw diff blobs from S3/local storage, repositories, commits, PR snapshots, evidence items, confidence scores, reconciliation flags, tickets, reports, assurance projects (requirements, findings, checks), milestones, PR checks, error events, SSO/integration credentials, and workspace users while preserving audit/billing compliance records with user/repo foreign keys cleared.

## 4. Secret Management & Rotation
`ENV=production` rejects startup unless:
- `JWT_SECRET` >= 32 bytes and not a dev default
- `SESSION_SECRET` >= 32 bytes and not a dev default
- `GITHUB_WEBHOOK_SECRET` is non-empty

Rotation procedure:
1. **`ENCRYPTION_KEY`:** Re-encrypt `workspace_sso_configs.client_secret` and secret-bearing `integrations.config_json` values before retiring the old key.
2. **`JWT_SECRET`:** Rotating invalidates all active access/refresh JWTs; schedule during maintenance or announce forced re-login.
3. **`GITHUB_WEBHOOK_SECRET` / `STRIPE_WEBHOOK_SECRET`:** Rotate in provider dashboard and environment together; failed deliveries remain in `webhook_events` (`status='failed'`) and can be replayed via `POST /admin/webhooks/{id}/replay`.

## 5. Incident Response Playbook
1. **Triage:** Check `GET /health/ready`, Operator Console Errors (`GET /admin/errors`), and failed webhooks (`GET /admin/webhooks?status=failed`).
2. **Containment:**
   - Compromised user/session: remove user (`DELETE /auth/users/{id}`) or revoke role/logout (`token_version += 1` + `refresh_tokens` revocation).
   - Compromised SCIM/MCP token: rotate via `POST /sso-config/rotate-scim-token` or MCP token rotation endpoint.
   - Compromised workspace/repo: suspend workspace via `PATCH /admin/workspaces/{id}`.
3. **Recovery:** Replay failed billing webhooks via `POST /admin/webhooks/{id}/replay` and trigger `sweep_pending_outbox` if Redis experienced downtime.
4. **Post-incident:** Export `audit_log_entries` (`GET /audit/export` or `GET /admin/audit`), document root cause, and add a regression test.
