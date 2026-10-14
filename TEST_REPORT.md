# VeriSprint — E2E QA Report

Branch: `qa/e2e-fixes`. In progress — this file is updated as testing proceeds.

## Summary

(filled in as the pass completes)

## Bugs found and fixed

## Built / created

## Unresolved / needs a decision

## How to re-run

```bash
# Backend tests
cd apps/api && .venv/bin/python -m pytest tests/ -q

# Type-check + lint each frontend app
cd apps/web && npx tsc --noEmit && npx eslint src
cd apps/admin && npx tsc --noEmit && npx eslint src
cd apps/marketing && npx tsc --noEmit && npx eslint src
```
