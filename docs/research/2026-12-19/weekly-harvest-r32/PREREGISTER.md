# R32 · Weekly opportunity coverage from new causal FX families

Registered 19 December 2026 ICT, **before** the Stage 1 grid ran. Mac only. No VM, box, broker, Demo, release or execution change. R29–R31 audits stay sealed and are not reopened. Previously studied history cannot supply fresh forward evidence.

## Hypothesis

R29–R31 failed because their opportunity set could not produce profitable exits in most calendar weeks while keeping native profit. R32 tests whether six new, economically motivated, strictly causal intraday FX families add enough independent edge and weekly coverage. Lock or allocation changes are out of scope until a standalone source passes.

## Phase A result used as a fixed input (saved R31 IS tables only)

[`r32_phase_a.py`](../../../../scripts/research/loop_tune/r32_phase_a.py) → `runs/weekly-harvest-r32-20261219/phase_a/`.

- Under the unchanged Joint portfolio rules, gold alone earned at most **+$150.83 Base / +$85.08 Stress** in IS (R31 policy 1/3 gold-only control). Native 5751 earned +$347.24 / +$295.27.
- So admitted FX must add at least **$196.41 Base and $210.18 Stress** in IS for Joint to beat native, unless FX also changes gold admission favourably. This is the **E1 bar**.
- The tapered risk budget was the first blocker for 82 of 128 original gold trades (policy 3 Base).

## Data and execution (unchanged from R31 except the new signals)

- IS 2015-01-01 to 2020-12-31 UTC via `harvest_r29_data.load_window` (IS access guard). No warmup before 1 January 2015; rows without valid features produce no signal.
- H1 bars only. No FX M1/M15 exists locally, so no lower-timeframe FX paths are fabricated.
- Priced: EURUSD and USDJPY (verified Exness contract metadata). GBPUSD and AUDUSD are **signal inputs and signal-only validation**. They have no verified cost or swap metadata, so their economics are blocked. Gold H1 is a signal input for GLD only.
- Execution: `harvest_r22.fill` track A, entry at the exact next H1 open, 16:00 UTC flat, stop-first, gap fills, friction ≤ 0.15·SL, 0.01 lot, modeled swap at 21:00 UTC with weekends and Wednesday triple. Stage 1 uses a compiled copy with exact scalar parity on every order of sampled configs.
- Costs: Base + swap and Stress + swap (1.5× spread and slippage, 1.3× debit swap). There are no no-swap comparisons. Historical cost status: `COST_INCONCLUSIVE`.

## Families ([`r32_signals.py`](../../../../scripts/research/loop_tune/r32_signals.py))

A feature row is the open time of a completed H1 bar and uses only bars at or before it. Cross-pair features use timestamps common to all inputs, with exact-timestamp lags.

| Family | Mechanism | Parameters |
|---|---|---|
| CS | Cross-sectional currency strength from four USD pairs. The zero-sum solve gives USD, EUR, GBP, AUD and JPY. Trade momentum or reversal when the pair's legs are the extreme ranks. | L 3/6/12/24 h, thr 0.5/1.0/1.5, rank extreme/either, mode mom/rev |
| PDS | Prior complete UTC day high or low is swept, then the bar closes back inside. Fade. | m 0/0.15/0.3 ATR, c 0/0.15 ATR |
| ASR | Completed Asia range (00–06 UTC bars) is swept during London, then the bar closes back inside. Fade. | m, c as PDS; Asia width w 0/1.5/3 ATR |
| OXT | Close extends k ATR from the observed 00:00 UTC open. Fade, optionally with a confirming bar. | k 1.5/2/2.5/3, confirm 0/1 |
| TPD | Prior complete day trend (close vs EMA N of daily closes). Intraday pullback of p ATR from today's extreme, then a confirming H1 close. | N 10/20/50, p 1/1.5/2 |
| GLD | Gold vs pair USD divergence over L hours (volatility-normalized). Catch-up or fade. | L 2/4/8, thr 1/1.5/2, mode catchup/fade |

Common grid: entry window Tokyo (entries 01–06 UTC), London (07–12) or both (ASR London only); ATR14/ATR56 regime all/low/high; stop 1.0/1.5/2.0 ATR14; target 1.0/1.5/2.0 R. One signal per pair per session per UTC day. Parameter scales 0.80/0.90/1.00/1.10/1.20 multiply every numeric signal parameter and the stop multiple. Lookbacks round to integers ≥ 2.

**Exact size:** 7,695 configurations (CS 3,888; GLD 1,458; TPD 729; OXT 648; PDS 486; ASR 486) × 2 priced pairs × 2 costs × 5 scales = **153,900 priced Stage 1 book paths**. Add 15,390 random-direction placebo paths (Base, scale 1) and 15,390 signal-only gross R paths for GBPUSD/AUDUSD. The pilot of 90 configs took about 4 s per 10 signal variants. The full run is estimated at under 10 minutes and under 1 GB on disk.

## Causality (must pass before any result is used)

[`r32_causality.py`](../../../../scripts/research/loop_tune/r32_causality.py) checks all 855 signal variants at scale 1 for four pairs. It uses eight cutoffs, including 2018-06-15 12:00 UTC, 2018-06-14 13:00 UTC and four annual boundaries. Each cutoff gets three modes: future rows ×1.35, ×0.65 and deleted. It adds 60 variants at scales 0.8 and 1.2. A deliberately leaking fixture must be flagged. Any earlier-order difference invalidates R32. The Stage 2 engine is the frozen R30/R31 engine, which retains its own outcome-release and future-risk prefix tests.

## Stage 1 gate S1 (per configuration, IS)

For **both** EURUSD and USDJPY, each as a single-position sequential book with the 30-minute cooldown:

1. Base net > 0 and Stress net > 0 at scale 1.00.
2. Stress net > 0 in 2015–18 and in 2019–20, assigned by exit.
3. Base net > 0 at all five scales.
4. Closed DD ≤ 15% at Base and Stress, scale 1.00.
5. No late flat.

No pair selection: a family that works on one pair only fails.

## Stage 1b · Multi-family ensemble (registered before Stage 1 ran)

Weekly coverage needs several independent sources. From the S1 survivors, take the top-ranked configuration of **each** family (ranking below, IS only; at most six). Merge their orders per pair into one single-position sequential book, ordered by entry time and earlier family index on ties, with the 30-minute cooldown. Then apply S1 to the ensemble at all five scales (each member scaled), both costs and both pairs. The ensemble is also measured against E1. If fewer than two families survive S1, Stage 1b is reported as not applicable. Members are never chosen by reserved data or by ensemble outcome. Family order and member choice are fixed before the ensemble is measured.

## Early-kill rule E1 and Stage 2

- If neither an S1 configuration nor the Stage 1b ensemble has EURUSD + USDJPY Stage 1 net of at least **$196.41 Base and $210.18 Stress**, Joint is declared unreachable on the "Joint net > Native" gate. Brakes and the shared slot only remove trades, so this is a decision rule, not a proof.
- In that case Stage 2 runs only as a diagnostic, on up to 20 IS-ranked representatives, through the frozen R30/R31 isolated and shared-FX engine (162 configurations × 2 arms × daily/weekly pace, D 5–22 within the five risk bands). No exhaustive Joint search and no reserved read.
- A reserved read requires all of the following: S1, Stage 2 isolated `pair_ok` for both pairs (R31 `r31_gates.measure`), positive shared FX at all IS centers and scales, and E1. Only then does one locked choice open pair ledgers first (OOS, then 2011–14 holdout), exactly as in R31.

## Ranking (IS only, declared order)

S1 pass → min over costs of the summed two-pair net → positive weeks (weaker cost) → lower worst DD → lower config id. Selection-bias diagnostics: real versus placebo distribution of summed Base net, best-of-N comparison, share of configurations positive on both pairs, and the family-level union of executable and profitable-exit weeks. Outcome-derived coverage is reporting only.

## Promotion gates

All R31 gates remain mandatory and unchanged. They include every calendar week positive, Joint net > native, Joint positive-week frequency > native, actual balance DD ≤ 15% (12% sensitivity, 22% legacy), positive years ≥ 11/16, native replay parity, full reconciliation and Comp_Step500_Cap8_DD12 sensitivity. Incomplete floating DD keeps DEPLOYMENT_BLOCKED. Any failure gives NO_PROMOTION.

## Amendments before the lock (no Stage 1 outcome had been computed)

1. Stage 1b multi-family ensemble added (section above).
2. The first full causality run (84,960 cases) found **28 violations**, all PDS on GBPUSD/AUDUSD, deletion mode, cutoff 2015-07-01 06:00 UTC. Cause: prior-day high/low were mapped only to days that were themselves complete (≥ 12 bars). Whether the current day would become complete is future information, and deleting its later bars removed its morning signals. Fix: use the most recent complete day strictly before each bar's day. Regression test added. The failed receipt is kept as `preflight/causality_run1_failed.json`. The harness was re-run in full before the lock.

## Amendments after the first lock (bug fixes found by independent review; recorded before the rerun)

The first locked Stage 1 run (lock.json) was analysed once. An independent read-only review then confirmed the defects below. None changes a decision rule. All fixes make the code match the text above or make gates stricter. Stage 1, Stage 1b, Stage 2, placebo and diagnostics were all re-run under `lock_v2.json`, and the v1 outputs are kept under `stage1_v1/` for comparison.

3. **Warmup rows (important).** Rows with an undefined ATR14/ATR56 ratio (the first ~56 IS bars) could trade in Stage 1 under regime "all", but the frozen engine marks them invalid. They are now warmup for every regime, as "rows without valid features produce no signal" already required.
4. **Reserved gate (important).** The permission check combined `any` results from different candidates. It is now evaluated for one candidate at a time: S1, E1 on Stage 1 net, Stage 2 `pair_ok`, and positive shared FX at all centers and scales. The stricter shared checks (Stress blocks, DD, flat) are reported but are not part of the registered gate.
5. **Loss weeks (nit).** The loss-week count now means net below −$0.005, matching the engine. It is reporting only.
6. **Harness coverage (nit).** Added cutoffs Monday 00:00, Wednesday 03:00/07:00 and 23:00. Added modes single-bar ×1.5 at T, fabricated bars inserted into missing hours, and high×3/low×0.3 spikes.
7. **Coverage union (report).** The registered family-level union of signal, executable and profitable-exit weeks is now computed (`r32_coverage.py`).
