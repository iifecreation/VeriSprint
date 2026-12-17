# Engine v3 at repository scale (synthetic, NOT_RELEASE_GATE)

Selection budget: 150 files. Generator: `scripts/perf_v3.py`.

| modules | files | case | snapshot | files seen | complete | caller fetched | status | correct | ms | peak MB |
|---|---|---|---|---|---|---|---|---|---|---|
| 20 | 108 | wired | selected | 108 | True | True | verified | True | 77.9 | 0.7 |
| 20 | 108 | dead | selected | 108 | True | True | contradicted | True | 68.3 | 0.4 |
| 20 | 108 | wired | full | 108 | True | True | verified | True | 71.5 | 0.4 |
| 20 | 108 | dead | full | 108 | True | True | contradicted | True | 68.1 | 0.4 |
| 200 | 1008 | wired | selected | 150 | False | True | verified | True | 138.9 | 1.5 |
| 200 | 1008 | dead | selected | 150 | False | True | partial | True | 132.7 | 1.4 |
| 200 | 1008 | wired | full | 1008 | True | True | verified | True | 615.9 | 4.2 |
| 200 | 1008 | dead | full | 1008 | True | True | contradicted | True | 640.0 | 4.0 |
| 1000 | 5008 | wired | selected | 150 | False | True | verified | True | 331.0 | 6.9 |
| 1000 | 5008 | dead | selected | 150 | False | True | partial | True | 313.8 | 6.8 |
| 1000 | 5008 | wired | full | 5008 | True | True | verified | True | 3454.8 | 22.0 |
| 1000 | 5008 | dead | full | 5008 | True | True | contradicted | True | 3423.4 | 20.6 |
| 3000 | 15008 | wired | selected | 150 | False | True | verified | True | 813.5 | 20.6 |
| 3000 | 15008 | dead | selected | 150 | False | True | partial | True | 802.8 | 20.2 |
| 3000 | 15008 | wired | full | 15008 | True | True | verified | True | 13161.0 | 64.9 |
| 3000 | 15008 | dead | full | 15008 | True | True | contradicted | True | 13108.8 | 62.0 |
