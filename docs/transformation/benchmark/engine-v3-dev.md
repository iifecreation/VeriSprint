# Engine v3 benchmark — corpus `dev` (NOT_RELEASE_GATE)

- Protocol `v3-e2e-1`, engine `3.0.0-alpha.1` (experimental), commit `89710c7`, generated 2026-12-16T16:58:36+00:00
- Labels: **designer (not independent)** — these numbers are not an independent evaluation.

| split | n | agreement | false approvals | critical false approvals | verified precision | abstention |
|---|---|---|---|---|---|---|
| all | 24 | 0.9583 | 0/20 | 0/15 | 1.0 | 4/24 |

Per-class (all):

| class | support | predicted | precision | recall | F1 |
|---|---|---|---|---|---|
| verified | 4 | 3 | 1.0 | 0.75 | 0.8571 |
| partial | 6 | 7 | 0.8571 | 1.0 | 0.9231 |
| contradicted | 8 | 8 | 1.0 | 1.0 | 1.0 |
| missing | 2 | 2 | 1.0 | 1.0 | 1.0 |
| inconclusive | 3 | 3 | 1.0 | 1.0 | 1.0 |
| unverifiable | 1 | 1 | 1.0 | 1.0 | 1.0 |

- Citations independently re-validated: 246/246 (1.0)
- Satisfied criteria with a valid supporting citation: 9/9; with relevant evidence (relevance.py): 9/9
- Implementation citations by relevance: irrelevant 25, relevant 78, weak 69
- Evidence level of each `verified` prediction: executed_test 2, test 1
- Latency: p50 8.22 ms, p95 13.58 ms, max 14.49 ms
- AI: enabled=False, calls=0, cost $0.0 (cap $0), rejected quotes 0, errors {}
- Fault injection: 336 runs, outcomes {'blocked': 270, 'contradicted': 66}, verified under fault: 0

Confusion (expected->predicted): contradicted->contradicted: 8, inconclusive->inconclusive: 3, missing->missing: 2, partial->partial: 6, unverifiable->unverifiable: 1, verified->partial: 1, verified->verified: 3
