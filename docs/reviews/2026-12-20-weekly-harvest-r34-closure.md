# Weekly Harvest R34 closure

**CLOSED · NO_RESULT.** The owner closed R34 on 20 December 2026 at 12:29 ICT. The study produced no economic inference, so native 5751 remains the benchmark. No promotion, forward shadow, Demo change or deployment follows.

## Record

| Stage | Outcome | Evidence |
|---|---|---|
| v1 (lock `84e35e28…a57b60ed`) | NO_RESULT. The A1.3 restart check failed in 2015–18 because the source lacks the 18:00 ET minute | [lock record](../research/2026-12-20/weekly-harvest-r34/LOCK.md), [verdict](2026-12-20-weekly-harvest-r34-verdict.md) |
| v2 (lock `b3d02434…6e1acc5e`) | NO_RESULT. The clock passed 1,229/1,230. Price QA failed both same-DST strata, 88/114 and 38/58 | [report](../research/2026-12-20/weekly-harvest-r34-v2/REPORT.md), [verdict](2026-12-20-weekly-harvest-r34-v2-verdict.md) |
| v3 | Not registered, locked or run. The code stays in the repo as an unregistered draft | `scripts/research/loop_tune/r34v3_*.py` |

R34 never reached native parity, gate masks, FMS P&L, the Joint stage or any placebo on real data. No reserved window was opened. `COST_INCONCLUSIVE` and `DEPLOYMENT_BLOCKED` remain in force.

## Exposure carried forward

Any later study that uses the same sources must disclose two exposures:

- The v2 per-event gold price offsets around all 191 IS events (2015–2020) have been seen.
- Reviewers have seen the gold timestamp structure, and the USMPD surprise values have been read.

Research on minute-level event timing over 2015–2020 IS gold therefore cannot claim to be blind. The daily and weekly series (GVZ, COT, Treasury real yield) were never evaluated against 5751. A future study may still test them, but only under a new preregistration that discloses the exposures above.

## Kept as-is

- Both locks and the v2 `evaluation/` receipts, which are gitignored. Keep them and do not edit them.
- External data under `data/research_cache/r34_external/`, with `manifest.tsv` for provenance.
- [Task book](../research/2026-12-20/weekly-harvest-r34/TASKBOOK.md), now marked closed, as a reference.

Verification still works: `r34_run verify` and `r34v2_run verify` each return rc 0.
