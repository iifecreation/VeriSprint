# Safe migration plan

Rules (from 02_ENGINE §Migrations): additive first, backfill in batches, verify counts, switch reads,
enforce constraints last, drop nothing until after the rollback window. Every migration has a working
`downgrade()` that does not destroy data added before the upgrade.

## Order

| Step | Change | Type | Rollback | Phase |
|---|---|---|---|---|
| M1 | `token_hash` columns for MCP and SCIM tokens; backfill SHA-256 of existing tokens; compare by hash; null out plaintext column | additive + backfill | downgrade restores nullable plaintext column (tokens must be re-issued; documented) | 1 |
| M2 | New roles `owner`, `reviewer`, `viewer` added to `UserRole` enum; first workspace admin backfilled to owner | additive enum | enum values left in place on downgrade (Postgres cannot drop enum values safely) | 1 |
| M3 | `workspace_id` on the 20 tenant tables that lacked it (the other 8 of the original 28 are global by design: operator accounts, contact messages, feature flags, outbox, pricing, refresh tokens, webhook log, workspaces) | additive + batched backfill + per-table trigger | drop triggers, functions, column | **done** (`d7e1f4b9a3c6`). Rehearsed twice (seed 2 workspaces × 20 tables, downgrade, upgrade, 42/42 rows resolved correctly). Trigger fills the column from the parent on every write and rejects a mismatched tenant. Rehearsal found the evidence append-only guard blocks the backfill; the migration disables it only for the backfill, under the table lock. **Remaining:** NOT NULL after verifying on staging data; switching tenant queries to filter on the new column. |
| M4 | `verdicts`, `evidence` provenance fields (tool version, model, prompt version, hash) | additive | drop new tables | 3 |
| M5 | `requirement_baselines` with source hash/version; `project_requirements.baseline_id` nullable | additive | drop | 3 |
| M6 | `clients`, `milestones`, `milestone_submissions`, `decisions`, `share_grants` | additive | drop | 4 |
| M7 | `usage_ledger` (reserved vs actual units, provider event ID unique) | additive | drop | 3/6 |
| M8 | Seed feature-flag rows for hidden legacy modules | data | delete seeded rows | 2 |

## Verification per migration
1. `alembic upgrade head` then `alembic downgrade -1` then `upgrade head` on a copy of production-shaped
   data (never real customer data for destructive tests).
2. Row counts before/after; every backfilled row resolves to exactly one workspace.
3. Full pytest suite.
