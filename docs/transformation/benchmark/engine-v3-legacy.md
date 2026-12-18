# Engine v3 benchmark — corpus `legacy` (NOT_RELEASE_GATE)

- Protocol `v3-e2e-1`, engine `3.0.0-alpha.1` (experimental), commit `89710c7`, generated 2026-12-16T16:58:38+00:00
- Labels: **AI draft (not human ground truth)** — these numbers are not an independent evaluation.

| split | n | agreement | false approvals | critical false approvals | verified precision | abstention |
|---|---|---|---|---|---|---|
| all | 100 | 0.54 | 0/88 | 0/62 | None | 14/100 |
| tuning | 67 | 0.5522 | 0/58 | 0/32 | None | 9/67 |
| heldout | 33 | 0.5152 | 0/30 | 0/30 | None | 5/33 |

Per-class (all):

| class | support | predicted | precision | recall | F1 |
|---|---|---|---|---|---|
| verified | 12 | 0 | None | 0.0 | 0.0 |
| partial | 36 | 67 | 0.5373 | 1.0 | 0.699 |
| contradicted | 32 | 3 | 1.0 | 0.0938 | 0.1714 |
| missing | 5 | 16 | 0.3125 | 1.0 | 0.4762 |
| inconclusive | 8 | 7 | 0.4286 | 0.375 | 0.4 |
| unverifiable | 7 | 7 | 1.0 | 1.0 | 1.0 |

- Citations independently re-validated: 140/140 (1.0)
- Satisfied criteria with a valid supporting citation: 0/0; with relevant evidence (relevance.py): 0/0
- Implementation citations by relevance: irrelevant 1, relevant 106, weak 33
- Evidence level of each `verified` prediction: none
- Latency: p50 1.44 ms, p95 3.35 ms, max 4.49 ms
- AI: enabled=False, calls=0, cost $0.0 (cap $0), rejected quotes 0, errors {}
- Fault injection: 1400 runs, outcomes {'blocked': 1376, 'contradicted': 24}, verified under fault: 0

Confusion (expected->predicted): contradicted->contradicted: 3, contradicted->inconclusive: 4, contradicted->missing: 10, contradicted->partial: 15, inconclusive->inconclusive: 3, inconclusive->missing: 1, inconclusive->partial: 4, missing->missing: 5, partial->partial: 36, unverifiable->unverifiable: 7, verified->partial: 12
