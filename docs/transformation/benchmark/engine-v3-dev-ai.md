# Engine v3 benchmark — corpus `dev` (NOT_RELEASE_GATE)

- Protocol `v3-e2e-1`, engine `3.0.0-alpha.1` (experimental), commit `89710c7`, generated 2026-12-16T11:15:25+00:00
- Labels: **designer (not independent)** — these numbers are not an independent evaluation.

| split | n | agreement | false approvals | critical false approvals | verified precision | abstention |
|---|---|---|---|---|---|---|
| all | 24 | 0.9167 | 0/20 | 0/15 | 1.0 | 3/24 |

Per-class (all):

| class | support | predicted | precision | recall | F1 |
|---|---|---|---|---|---|
| verified | 4 | 3 | 1.0 | 0.75 | 0.8571 |
| partial | 6 | 8 | 0.75 | 1.0 | 0.8571 |
| contradicted | 8 | 8 | 1.0 | 1.0 | 1.0 |
| missing | 2 | 2 | 1.0 | 1.0 | 1.0 |
| inconclusive | 3 | 2 | 1.0 | 0.6667 | 0.8 |
| unverifiable | 1 | 1 | 1.0 | 1.0 | 1.0 |

- Citations independently re-validated: 247/247 (1.0)
- Satisfied criteria with a valid supporting citation: 9/9
- Latency: p50 5918.3 ms, p95 10543.63 ms, max 11573.16 ms
- AI: enabled=True, calls=36, cost $0.3608 (cap $1.0), rejected quotes 0, errors {}

Confusion (expected->predicted): contradicted->contradicted: 8, inconclusive->inconclusive: 2, inconclusive->partial: 1, missing->missing: 2, partial->partial: 6, unverifiable->unverifiable: 1, verified->partial: 1, verified->verified: 3
