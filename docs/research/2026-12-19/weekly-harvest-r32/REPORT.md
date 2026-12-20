# Weekly Harvest R32 — Weekly Opportunity Coverage

Run date: 20 December 2026 ICT. Mac only. IS window only: 2015-01-01 to 2021-01-01, 314 weeks.
Machine outputs: [`runs/weekly-harvest-r32-20261219/`](../../../../runs/weekly-harvest-r32-20261219/).
Registered design: [PREREGISTER.md](PREREGISTER.md), locked by `lock.json`, then superseded by `lock_v2.json` after a bug fix described below. Every number in this report comes from the v2 rerun. The v1 outputs are kept in `*_v1/` directories for comparison only.

## Verdict

**NO_PROMOTION. Native 5751 stays the benchmark.** The Selected26b8 Demo contract is unchanged.

None of the 7,695 preregistered H1 FX configurations, and no ensemble of them, adds enough to clear the E1 bar. The bar is the net FX must add to the best gold-only Joint control to match native: **+$196.41 Base / +$210.18 Stress**. The best S1 FX book (a two-member ensemble) earned +$159.48 Base / +$148.71 Stress in isolation. Under the frozen R31 Joint engine its best IS account earned +$230.56 Base against native +$347.24. No Joint combination beat native, and the best one was positive in at most 99 of 314 weeks. The reserved OOS and holdout windows stay sealed (`reserved_read_permitted=false`).

The deeper finding: on these H1 rules at 0.01 lot, any FX directional edge is small. The S1 gates find 6 real survivors and none in 10 random-direction seeds, so a weak effect exists in a few rules. But the best real configuration (+$189.36 summed Base) is beaten by random direction in 4 of 10 seeds. Median gross P&L per trade before costs is negative in every one of the six families. The surviving effect is far too small to cover the gap to native.

## Benchmark (unchanged)

| Window | Net | PF | Positive weeks | DD |
|---|---|---|---|---|
| IS | +347.24 | 1.80 | 31/314 | 13.47% |
| OOS | +3094.32 | 4.18 | 53/307 | 20.70% |
| Holdout | +149.73 | 1.38 | 24/209 | 14.26% |

Stress: IS 295.27, OOS 3016.06, holdout 116.54. Positive years: 11/16. R32 measured only the IS row. The R32 weekly-close reproduction gives native IS weekly DD 13.47% Base and **15.32% Stress** ([summary.csv](../../../../runs/weekly-harvest-r32-20261219/report/summary.csv)). The stress figure is a weekly-close measure from `r32_report.py`, not the frozen promotion measure. It is recorded as an observation and changes nothing.

## Phase A — opportunity diagnostics

Source: saved R31 IS tables. [phase_a/](../../../../runs/weekly-harvest-r32-20261219/phase_a/)

| Book | No valid candidate | Only losing candidates | Profitable candidate, realized ≤0 | Realized positive | Ceiling |
|---|---|---|---|---|---|
| FX Base | 153 | 71 | 23 | 67 | 90 |
| FX Stress | 199 | 49 | 16 | 50 | 66 |
| Joint Base | 116 | 92 | 44 | 62 | 106 |
| Joint Stress | 146 | 80 | 41 | 47 | 88 |

- No week lacks market data.
- Even with perfect hindsight on the R31 candidate set, at most 106 of 314 Joint weeks contained a profitable exit. Positive every week was out of reach before R32 began.
- Structural gap: the best gold-only control under Joint rules earned +$150.83 Base / +$85.08 Stress (policy 1, group 13–15). Native earns +$347.24 / +$295.27, which sets the E1 bar.
- The dominant native blocker is the risk budget taper: 82 native trades excluded under policy 1, with historical net +$452.70. That is a description of history, not recoverable profit.

## Phase B — new causal FX families (Stage 1)

Six families, 855 signal variants, 7,695 priced configurations: CS 3,888, GLD 1,458, TPD 729, OXT 648, PDS 486, ASR 486. Each was priced on EURUSD and USDJPY, Base and Stress, at scales 0.8/0.9/1.0/1.1/1.2, giving 153,900 priced paths in 214 s. Placebo: 15,390 paths. GBPUSD/AUDUSD: 15,390 gross-R paths, signal-only (no verified cost or swap metadata, so no economic evaluation).

Execution: R22 track A. Entry at the next H1 open, 16:00 UTC flat, stop-first, gap fills, friction ≤0.15·SL, 0.01 lot, swap at the 21:00 UTC rollover (Wednesday triple), 30-minute cooldown. Fill parity against `harvest_r22.fill`: 70,595 orders, 0 mismatches.

### S1 funnel (cumulative, both pairs must pass)

| Step | EURUSD alone | USDJPY alone | Both, cumulative |
|---|---|---|---|
| Base center > 0 | 1,816 | 1,661 | 747 |
| Stress center > 0 | 1,464 | 1,559 | 493 |
| Both IS Stress blocks (2015–18, 2019–20) > 0 | 478 | 622 | 86 |
| All five Base scales > 0 | 325 | 433 | 12 |
| DD ≤ 15% | 4,243 | 4,329 | 12 |
| No late exits | 6,905 | 6,209 | **6** |

S1 survivors by family: CS 2, OXT 4, all others 0. [families.csv](../../../../runs/weekly-harvest-r32-20261219/analysis/families.csv)

| Config | Rule | Sum Base | Sum Stress | Weak weeks | Worst DD |
|---|---|---|---|---|---|
| 1995 | CS L12 momentum, extreme rank, thr 0.5, London, high vol, SL 2.0, TP 1.0 | 107.05 | 88.04 | 97 | 4.56% |
| 5447 | OXT confirm 1, k 3.0, Tokyo, high vol, SL 1.0, TP 2.0 | 43.98 | 54.80 | 10 | 1.78% |
| 5446 | OXT same, TP 1.5 | 39.75 | 51.37 | 10 | 1.78% |
| 2965 | CS L24 momentum, extreme, thr 0.5, London, high vol, SL 1.5, TP 1.5 | 38.13 | 22.39 | 80 | 7.57% |
| 5429 | OXT confirm 1, k 3.0, Tokyo, all vol, SL 1.0, TP 2.0 | 29.47 | 47.58 | 11 | 2.89% |
| 5445 | OXT same as 5447, TP 1.0 | 24.63 | 33.79 | 11 | 1.78% |

Higher-earning configs failed S1. For example, GLD 6641 (182.83 / 142.77) and CS 3059 (180.21 / 141.31) failed scale or block stability. [stability.csv](../../../../runs/weekly-harvest-r32-20261219/report/stability.csv) shows that cfg1995 USDJPY Stress drops from +47.14 at scale 1.0 to −1.09 at 1.1, which is the kind of fragility the gates exist to catch.

### Placebo (random direction, same timing and exits)

| | Real | Placebo |
|---|---|---|
| Median summed Base | −55.13 | −44.97 |
| 90th percentile | 15.42 | 10.62 |
| 99th percentile | 98.10 | 63.75 |
| Best | 189.36 | 212.89 |
| Share positive on both pairs | 9.7% | 6.3% |
| Share of real configs above placebo best | 0.0% | — |

The real distribution has a slightly fatter right tail, but its best config is beaten by a random-direction book. The median real config is worse than the median placebo. Selecting the top of 7,695 configs is mostly selecting noise.

Full S1 funnel under random direction, 10 seeds ([placebo_s1.json](../../../../runs/weekly-harvest-r32-20261219/analysis/placebo_s1.json)):

| | Real | Placebo (10 seeds) |
|---|---|---|
| S1 survivors | 6 | 0 in every seed |
| Share with Base center > 0 on both pairs | 9.71% (747/7,695) | 6.34%–7.04% |
| Best summed Base | 189.36 | 148.61–316.25 (median 188.71); 4 of 10 seeds above real |
| E1 configs | 0 | 0 |

So the S1 gates do separate real rules from random direction a little. No placebo seed produced an S1 survivor, and the real share of both-positive configs is about 3 points above every seed. That is weak evidence of a small real effect in a few rules. Raw best-of-grid net, by contrast, is no evidence at all: random direction beats it in 4 of 10 seeds.

### Cost wall

[costwall.csv](../../../../runs/weekly-harvest-r32-20261219/analysis/costwall.csv). Gross = zero spread, slippage and swap.

| Family | Configs | Both gross > 0 | Both Base > 0 | Median gross sum | Median gross per trade | Cost per trade EURUSD / USDJPY |
|---|---|---|---|---|---|---|
| CS | 3,888 | 1,058 | 471 | −5.07 | −0.017 | 0.099 / 0.146 |
| GLD | 1,458 | 441 | 223 | −1.49 | −0.010 | 0.097 / 0.141 |
| PDS | 486 | 128 | 24 | −1.38 | −0.011 | 0.104 / 0.184 |
| TPD | 729 | 61 | 13 | −54.55 | −0.077 | 0.099 / 0.146 |
| OXT | 648 | 32 | 16 | −45.30 | −0.099 | 0.088 / 0.146 |
| ASR | 486 | 12 | 0 | −38.04 | −0.098 | 0.093 / 0.165 |

Every family loses before costs at the median. CS has 27% of configs gross-positive on both pairs, close to the 25% expected if each pair were a coin flip. Costs widen the loss, but they do not create it.

### Coverage union

[coverage_union.csv](../../../../runs/weekly-harvest-r32-20261219/analysis/coverage_union.csv). Weeks (of 314) in which at least one config of a scope had a signal, an executable order, or a profitable exit (ceiling).

| Scope | Signal | Exec Base | Ceiling Base | Ceiling Stress |
|---|---|---|---|---|
| All 7,695 configs | 313 | 313 | 313 | 313 |
| 6 S1 survivors | 219 | 215 | 146 | 136 |

The family union touches almost every week, but only by switching rules after the fact. The six survivors together could have reached at most 146 profitable weeks with perfect hindsight.

## Stage 1b — ensemble

The ensemble combined the top-ranked CS and OXT survivors: cfg1995 + cfg5447. It passed S1.

| Book | Base net | Stress net | Positive weeks Base | Weekly DD Base |
|---|---|---|---|---|
| Ensemble EURUSD | 70.68 | 68.06 | 48 | 3.24% |
| Ensemble USDJPY | 88.79 | 80.65 | 61 | 3.68% |
| Ensemble FX (sum of isolated) | **159.48** | **148.71** | 82 | 4.23% |
| E1 bar | 196.41 | 210.18 | — | — |

E1 not reached: no single S1 config and not the ensemble. Compounded with the R19 rule from $400 at 0.01 lot, ensemble FX ends at $559.48 Base / $548.71 Stress, with 4.72% / 4.61% DD over 256 / 237 trades ([compounding.csv](../../../../runs/weekly-harvest-r32-20261219/report/compounding.csv)).

## Stage 2 — frozen R30/R31 engine

All six survivors and the ensemble were run through `fx_events → en.align → en.batch`: 162 configs × 2 arms × 2 paces each. [stage2.csv](../../../../runs/weekly-harvest-r32-20261219/analysis/stage2.csv)

- `pair_ok` rows: cfg5447 weekly (48 priority / 39 reserve) and cfg2965 daily (84 / 72). All other candidates had 0.
- Best shared FX Base: ensemble daily 72.98 (Stress 72.35). Best for any single config: cfg1995 daily 72.06.
- E1 never reached in Stage 2.

Risk bands: the best shared FX value of min(Base, Stress) at scale 1.0, grouped by the engine's configured risk parameter D (5–22%). These are configured bands, not realized DD.

| Candidate | 5–8 | 9–12 | 13–15 | 16–18 | 19–22 |
|---|---|---|---|---|---|
| Ensemble, daily, priority | 72.35 | 72.35 | 72.35 | 72.35 | 72.35 |
| Ensemble, weekly, priority | 48.49 | 48.49 | 48.49 | 48.49 | 48.49 |
| cfg1995, daily, priority | 64.52 | 57.48 | 57.48 | 57.48 | 57.48 |
| cfg5447, weekly, priority (pair_ok) | 27.07 | 27.07 | 27.07 | 27.07 | 27.07 |
| cfg2965, daily, priority (pair_ok) | 1.74 | 20.92 | 20.92 | 20.92 | 20.92 |

Above 9–12, a wider band changes nothing. The 5–8 band binds only for cfg2965 (which falls to 1.74) and cfg1995 (which is higher at 64.52). Risk room is not the binding constraint above 9%.
- Reserved gate per candidate ([reserved_gate.csv](../../../../runs/weekly-harvest-r32-20261219/analysis/reserved_gate.csv)): `all_registered=false` for every candidate, so OOS and holdout were not read.

## Phase D diagnostic — Joint IS with cached R31 gold

`r32_joint_diag.py` reproduces the R31 gold-only control exactly: 150.82846 Base and 85.08239 Stress for both R31 and R32. It then runs each FX candidate through `r31_joint.cell_metrics` (4 lock policies × 162 params).

| Candidate | Base best net (FX / gold) | Stress best net | Max positive weeks Base |
|---|---|---|---|
| Ensemble | **230.56** (82.34 / 148.22) | 122.59 | 99 |
| cfg5447 | 221.40 (26.28 / 195.12) | 211.42 | 36 |
| cfg2965 | 211.51 (25.99 / 185.52) | 174.31 | 85 |
| cfg5446 | 209.69 | 207.19 | 35 |
| cfg5445 | 152.67 | 190.84 | 33 |
| cfg5429 | 147.90 | 203.05 | 29 |
| cfg1995 | 124.91 | 28.15 | 79 |
| Gold-only control | 150.83 | 85.08 | 24 |
| Native 5751 | 347.24 | 295.27 | 31 |

No candidate beats native in either cost case. FX changes the gold path: cfg5447 lets gold earn 195.12, more than the gold-only 150.83. E1 is therefore a screening rule, not a proof of impossibility, and the full Joint check was run for every survivor anyway.

### Gold attribution (ensemble, daily, arm 0, D6, policy 0)

[gold_attribution.csv](../../../../runs/weekly-harvest-r32-20261219/report/gold_attribution.csv). Native gold candidates by first blocker.

| Case | Chosen | Risk budget | Occupied / cooldown | Daily or weekly brake | Pace or lock |
|---|---|---|---|---|---|
| Base | 63 (net 148.22) | 31 (9.97) | 33 (165.73) | 29 (121.09) | 41 (142.71) |
| Stress | 30 (51.13) | 118 (369.31) | 17 (33.83) | 14 (−7.97) | 18 (56.70) |

This table compares two different cells. Gold-only is shown at its own best cell (policy 1, D 13), the ensemble at its best cell (policy 0, D 6), and the Stress row reuses the Base-best cell. The blocker counts therefore mix the effect of FX with the effect of the settings, and they do not measure displacement.

`r32_matched_gold.py` was written after the v2 run as a diagnostic. It was not preregistered and selects nothing. It was added to `pipeline.sh` afterwards, so that file now lists one step more than the v2 run executed.

A matched comparison holds the cell fixed (same pace, arm, mode, filter, D and policy). Gold-only has no FX, so it is matched on mode, filter, D and policy. Source: [matched_gold.csv](../../../../runs/weekly-harvest-r32-20261219/analysis/matched_gold.csv), from `scripts/research/loop_tune/r32_matched_gold.py`. Each row covers 2,592 cells.

| Candidate | Cells where gold falls, Base / Stress | Median gold change, Base / Stress | Gold at best cell vs gold-only at that cell, Base |
|---|---|---|---|
| Ensemble | 67% / 67% | −48.31 / −24.29 | 148.22 vs −18.52 (8 gold trades → 63) |
| cfg1995 | 83% / 81% | −82.63 / −23.15 | 69.25 vs 44.39 |
| cfg5447 | 18% / 25% | +30.20 / +54.36 | 195.12 vs 150.83 |
| cfg5446 | 40% / 25% | +2.92 / +74.35 | 206.02 vs 150.83 |
| cfg2965 | 34% / 51% | +19.31 / −0.74 | 185.52 vs −16.62 |
| cfg5429 | 54% / 40% | −6.80 / +4.56 | 153.16 vs −4.02 |
| cfg5445 | 67% / 30% | −8.01 / +54.36 | 139.67 vs 150.83 |

The effect depends on the candidate, not on the family. cfg1995 and the ensemble lower gold in 67–83% of cells. cfg5447 and cfg5446 raise it in most cells. cfg2965, cfg5429 and cfg5445 are mixed. At the best cells, FX raised gold above gold-only at the same cell for every candidate except cfg1995 Stress and cfg5445 Base. A likely explanation, not tested here, is that FX profit eases the DD taper and lets more gold trades through. For example, at the ensemble's D 6 cell, gold-only takes 8 gold trades and the ensemble book takes 63. The best cells are selected for maximum net, so they favour this interaction. Displacement is not a consistent cause of failure.

## Comparison with earlier rounds

Copied from the existing ROOT_CAUSE_LOG and REPORT entries for R29–R31. Each round used a different Joint definition, so the rows are context, not a like-for-like ranking. The like-for-like comparison is best-of-grid against best-of-grid: R32 230.56 vs R31 35.02 Base. R32 clears the gold-only control (150.83); R31 did not.

| Round | IS result (Base) | Source |
|---|---|---|
| R29 | Admitted FX +36.93, gold contribution 155.02 | ROOT_CAUSE_LOG Round 29 |
| R30 | FX +25.06 to gold 124.94 | ROOT_CAUSE_LOG Round 30 |
| R31 | Separate locks −38.18 (64/314); locked diagnostic −20.50 (62/314); best-of-grid Joint 35.02 Base / 32.79 Stress | REPORT Round 31; `phase_a/structural_gap.csv` |
| R32 | Best-of-grid Joint +230.56 Base / 211.42 Stress (best Base: FX 82.34, gold 148.22), at most 99/314 | this report |
| Native 5751 | +347.24 (31/314) | benchmark |

## Weekly, annual and worst weeks

Interactive offline dashboard: [weeks.html](../../../../runs/weekly-harvest-r32-20261219/report/weeks.html). Tables: [weekly.csv](../../../../runs/weekly-harvest-r32-20261219/report/weekly.csv), [yearly.csv](../../../../runs/weekly-harvest-r32-20261219/report/yearly.csv), [worst_weeks.csv](../../../../runs/weekly-harvest-r32-20261219/report/worst_weeks.csv).

| Book (Base) | Net | Positive | Negative | Flat | Weekly DD | Worst week | Longest non-positive run |
|---|---|---|---|---|---|---|---|
| Native 5751 | 347.24 | 31 | 55 | 228 | 13.47% | −22.72 | 52 |
| Gold-only control | 150.83 | 24 | 35 | 255 | 10.35% | −17.81 | 52 |
| Joint diag (ensemble) | 230.56 | 91 | 78 | 145 | 5.66% | −19.52 | 39 |
| Ensemble FX (isolated) | 159.48 | 82 | 74 | 158 | 4.23% | −6.98 | 16 |

| Year (Base) | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 |
|---|---|---|---|---|---|---|
| Native 5751 | −6.23 | +120.18 | −42.40 | −6.56 | +52.03 | +230.22 |
| Joint diag (ensemble) | −2.12 | +156.00 | −26.18 | +9.04 | +60.20 | +33.61 |
| Ensemble FX (isolated) | +20.59 | +87.94 | −0.29 | +22.77 | +3.03 | +25.44 |

The ensemble FX book smooths 2015–2018, but in Joint form it gives up most of native's 2020 gold profit (+33.61 vs +230.22). Under Stress, the Joint book's 2018–2020 sum is only −0.65. Ensemble FX's worst week is 30 Nov 2015 (−6.98).

## Gate failures

| Gate (R31, unchanged) | Result |
|---|---|
| S1 standalone, both pairs | 6/7,695 pass, plus the ensemble |
| E1 (FX adds ≥196.41 Base / 210.18 Stress) | **FAIL** for every candidate; best 159.48 / 148.71 |
| Stage 2 shared FX reaches E1 | **FAIL**; best 72.98 |
| Joint IS beats native Base net | **FAIL**; best 230.56 < 347.24 |
| Joint IS beats native Stress net | **FAIL**; best 211.42 < 295.27 |
| Positive every week | **FAIL**; best 99/314 |
| Reserved OOS / holdout | Not opened (prerequisite gates failed) |
| GBPUSD / AUDUSD | Signal-only, no verified cost metadata, no economic claim |

## Root cause

1. **Only a weak H1 FX edge at 0.01 lot.** S1 survivors appear only with real direction (6 vs 0 in 10 placebo seeds), so the gates catch something real. But median gross per trade is negative in every family, gross-positive shares are near chance, best-of-grid net is matched by random direction, and the survivors are fragile across scales. What survives is a small effect concentrated in a few rules.
2. **Small FX P&L units cannot fill a ~$196 structural gap.** At 0.01 lot, FX trades net cents to a few dollars, while one native gold trade nets tens of dollars. Even a clean, uncorrelated FX book would need an edge several times larger than anything found.
3. **The FX effect on gold in a shared account depends on the candidate.** Matched cell by cell, cfg1995 and the ensemble lower gold net in 67–83% of cells. cfg5447 and cfg5446 raise it in most (cfg5447: 82% of Base cells, median +30.20). cfg2965, cfg5429 and cfg5445 are mixed. Easing of the DD taper is a likely but untested explanation for the gains. Displacement does not explain the failure in general, though it adds to it for cfg1995 and the ensemble.
4. **Weekly coverage is limited by opportunity, not by rule search.** The Phase A Joint ceiling is 106/314. The six survivors reach at most 146/314 with hindsight. Positive every week is not reachable with the current opportunity set under these gates.

## R33 proposal (needs owner decision)

R32 shows that more H1 FX rule search inside one shared account is not productive. Two directions remain that do not weaken any gate:

1. **Gold M15 complementary sleeve (recommended first).** Build M15 bars from the verified XAUUSD M1 data, never fabricated. Search a preregistered complementary family that trades only in weeks native does not, at native-comparable size, with the same causality harness, placebo and cost wall applied as the first kill test. Larger P&L units address root cause 2, and the instrument already has verified costs.
2. **Independent-account definition (conditional).** Priority 8 already asks for strategies "scalable across independent accounts". If the owner defines the portfolio as native 5751 on its own account plus a second account, native gold stays untouched by FX. Matched-cell evidence shows that sharing hurts some candidates and helps others (root cause 3). Separate accounts also give up any taper-easing benefit (untested), so this option only helps if the second account carries a sleeve with a real edge of its own. This changes the portfolio definition, not the gates, so it requires an explicit owner decision before any test. Every gate would still apply to the combined book, with both accounts' DD reported.

Root cause 1 is not fixed by either direction. Any R33 FX component must beat its placebo before Joint work starts.

## Causality and audit record

- Strict causality: features at τ use bars with open ≤ τ, entry at τ+1h, exact-timestamp lags, cross-pair intersection index.
- Prefix-perturbation harness v2: 12 cutoffs × 6 modes (×1.35, ×0.65, delete, single bar ×1.5, inserted bars, high/low spikes) on every one of 855 signal variants. **249,120 cases, 0 violations.** The leak fixture (same-day last close) was flagged in 9 of 16 fixture cases. [preflight/causality.json](../../../../runs/weekly-harvest-r32-20261219/preflight/causality.json)
- Causality run 1 found 28 violations: previous-day high/low were mapped only to complete days, so deleting future bars changed PDS on GBP/AUD at 2015-07-01 06:00. Fixed by searchsorted on the prior complete day, with a regression test, before the first lock.
- Independent adversarial review (fresh context) found no lookahead and added 19,008 cases with 0 violations. It confirmed two important bugs, both fixed before v2:
  - warmup rows with an undefined ATR ratio were tradable in Stage 1 (38 orders in early January 2015);
  - the reserved gate mixed different candidates and is now evaluated per candidate.
  Nits fixed: loss-week definition, test docstring path, harness coverage, coverage union.
- Two deviations are stricter only: the Stage 2 E1 check and `shared_ok`.
- `lock_v2.json` supersedes `lock.json` with the reason recorded. `verify_lock()` passes on the current sources.
- Fingerprints: [lock_v2.json](../../../../runs/weekly-harvest-r32-20261219/lock_v2.json) · [screen_receipt.json](../../../../runs/weekly-harvest-r32-20261219/stage1/screen_receipt.json) · [report/receipt.json](../../../../runs/weekly-harvest-r32-20261219/report/receipt.json) · [phase_a/receipt.json](../../../../runs/weekly-harvest-r32-20261219/phase_a/receipt.json)
- Data views (SHA-256) are recorded in `stage1/screen_receipt.json` and `analysis/analysis.json`.
- v1 → v2: S1 survivors, the ensemble, E1 and the Joint verdict are unchanged. The cumulative Base-center count moved from 744 to 747 after warmup gating.

## Tests

- `tests/test_r32_research.py` with `-W error`: **13 passed**.
- Weekly + loop regression suite (`tests/test_weekly*.py`, `test_loop_tune.py`, harvest R21–R29, R29–R32): **640 passed, 4 warnings, 187 subtests passed** in 64.6 s. The 640 include the 13 R32 tests.
- Ruff on `r32_*.py` and the R32 test: 5 unused-import warnings (F401) in `r32_costwall.py`, `r32_coverage.py` and `r32_report.py`. They are left as is, because changing those files would invalidate the source hashes recorded in `screen_receipt.json`. `r32_matched_gold.py` passes cleanly. Log: [regression.log](../../../../runs/weekly-harvest-r32-20261219/regression.log).

## Not verified

- OOS and holdout performance of any R32 candidate (sealed by design).
- Continuous floating DD (closed and weekly-close DD only).
- Live costs (R20 model only; `COST_INCONCLUSIVE` stays).
- GBPUSD/AUDUSD economics: ยังไม่ยืนยัน (no verified cost or swap metadata).
