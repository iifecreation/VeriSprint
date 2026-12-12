# Runbook: backup and restore (Postgres)

Status: rehearsed locally on 2026-12-11 against a throwaway database with seeded
test data (see release-candidate.md). **Not yet rehearsed on staging or with
production-sized data**, so restore times below are not an RTO.

## Backup

```bash
pg_dump -Fc -d "$DB" -f verisprint-$(date -u +%Y%m%dT%H%MZ).dump
```

Custom format (`-Fc`) so single tables can be restored. Store backups outside
the database host, encrypted, with access limited to operators.

## Restore into a new database

1. Create the database and the pgvector extension **as a superuser first**.
   The app role can't create extensions; without this step every table with a
   vector column fails to restore while the rest succeed, which is easy to miss.
   ```bash
   createdb -O verisprint "$NEW_DB"
   psql -d "$NEW_DB" -c "create extension vector"
   ```
2. Restore everything except extension entries (already created; restoring
   their comment needs the extension owner):
   ```bash
   pg_restore -l backup.dump | grep -v " EXTENSION " > restore.list
   pg_restore -d "$NEW_DB" --no-owner --role=verisprint -L restore.list backup.dump
   ```
   Expect exit 0 and no errors. Any error means an incomplete restore.
3. Check the schema version matches the release: `alembic current` should print
   the release's head revision.
4. Compare row counts for **every** table with the source (or with the last
   known counts), not a sample.
5. Point a copy of the API at the restored database and check `/health/ready`,
   sign-in, and that a user sees only their own workspace.

## Rollback of a release

Database rollbacks are by compatible migration, never by dropping data:
`alembic downgrade <previous head>` was rehearsed for this release over seeded
data and kept every pre-existing row (see release-candidate.md). Tables added by
the release are dropped by the downgrade, with their data; take a backup first.
